"""
FIGMENT Services — Merchant intelligence (spec §5).

Resolves what we know about the payee, in a strict lookup order:

    1. Redis   — the hot reference cache
    2. MongoDB — ``merchant_profiles``, the authoritative record
    3. Default — an explicit "unknown merchant" result

The order matters for both latency and correctness. Redis answers in under a
millisecond, MongoDB is the source of truth when the cache has expired, and the
default is deliberately *explicit* rather than silently zero-risk: an unknown
payee is a legitimate risk signal (spec §5's new-merchant case), and the caller
needs to be able to tell "we looked and found nothing" apart from "this merchant
is known to be safe".

Nothing here is a per-user learning step, so it is not gated on ALLOW: merchant
profiles are global reference data. Per-user merchant trust lives in the
baseline cache and *is* ALLOW-gated.

Privacy (§12): the Redis key is derived from ``hash_receiver_id(receiver_vpa)``,
not from the VPA itself, and the cached value carries the hashed merchant
identifier. An earlier version keyed on the raw VPA — ``merchant:ramesh@oksbi:risk``
— which put a real UPI ID in a Redis keyspace that anything with ``KEYS *`` could
enumerate. The merchant *name* is still stored in the clear, deliberately: it is
a display label the explainability engine has to echo back to the user ("Payment
to Swiggy"), not one of the four identifiers §12 names.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from app.utils.hashing import hash_merchant_id, hash_receiver_id
from app.utils.logger import get_logger

logger = get_logger(__name__)

CACHE_TTL_SECONDS = 3600


def merchant_cache_key(receiver_vpa: str) -> str:
    """Redis key for a receiver's merchant reputation.

    Exported rather than private because ``training/bootstrap_database`` seeds
    exactly these keys. If the two derivations ever drift, the bootstrap silently
    warms a keyspace nothing reads and every request falls through to MongoDB —
    a pure-performance regression with no failing test, which is the worst kind.
    Both call sites go through this function so that cannot happen.
    """
    return f"merchant:{hash_receiver_id(receiver_vpa)}:risk"


class MerchantIntelligenceService:
    """Read-through merchant reputation lookup."""

    def __init__(self, merchant_repo, cache=None):
        self.merchant_repo = merchant_repo
        self.cache = cache

    async def lookup(
        self, receiver_vpa: str, merchant_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Resolve merchant reputation for a receiver VPA.

        Never raises: a datastore problem degrades to the unknown-merchant
        result rather than failing the transaction.
        """
        if not receiver_vpa:
            return self._unknown(merchant_name)

        # 1. Redis
        if self.cache is not None:
            try:
                payload = await self.cache.get(merchant_cache_key(receiver_vpa))
            except Exception as exc:
                logger.warning("Merchant cache read failed for %s: %s", receiver_vpa, exc)
                payload = None
            if payload:
                try:
                    return self._normalise(json.loads(payload), "REDIS", merchant_name)
                except (TypeError, ValueError):
                    logger.warning("Discarding malformed merchant cache entry for %s", receiver_vpa)

        # 2. MongoDB
        try:
            document = await self.merchant_repo.get_merchant_by_vpa(receiver_vpa)
            if document is None and merchant_name:
                document = await self.merchant_repo.get_merchant_by_name(merchant_name)
        except Exception as exc:
            logger.warning("Merchant profile read failed for %s: %s", receiver_vpa, exc)
            document = None

        if document:
            resolved = self._normalise(document, "MONGODB", merchant_name)
            await self._warm_cache(receiver_vpa, resolved)
            return resolved

        # 3. Default unknown
        return self._unknown(merchant_name)

    async def _warm_cache(self, receiver_vpa: str, resolved: Dict[str, Any]) -> None:
        """Populate Redis after a MongoDB hit so the next lookup is a cache hit."""
        if self.cache is None:
            return
        try:
            await self.cache.set(
                merchant_cache_key(receiver_vpa),
                json.dumps({
                    # Already hashed by _normalise. hash_merchant_id is
                    # idempotent, so the read path can re-normalise this value
                    # without double-hashing it into a different namespace.
                    "merchant_id_hash": resolved["merchant_id_hash"],
                    "merchant_name": resolved["merchant_name"],
                    "category": resolved["merchant_category"],
                    "risk_score": resolved["merchant_risk_score"],
                    "blacklisted": resolved["receiver_blacklisted"],
                }),
                CACHE_TTL_SECONDS,
            )
        except Exception as exc:
            logger.warning("Merchant cache warm failed for %s: %s", receiver_vpa, exc)

    @staticmethod
    def _normalise(
        payload: Dict[str, Any], source: str, merchant_name: Optional[str]
    ) -> Dict[str, Any]:
        """Flatten a Redis or MongoDB payload into one shape.

        The two stores use slightly different key names (``risk`` vs
        ``risk_score``, ``category``), so both spellings are accepted here rather
        than being papered over at every call site. Likewise MongoDB holds a raw
        ``merchant_id`` while Redis holds ``merchant_id_hash``; both are read and
        the output is always the hash.

        The field is named ``merchant_id_hash`` rather than ``merchant_id``
        because it no longer carries ``MCH001`` — §12 lists the merchant
        identifier as an identifier to hash, and this value is written into Redis
        and into the fraud log's stored feature blob. Naming it accurately means
        a future reader cannot mistake it for something joinable against
        ``merchant_profiles.merchant_id``.
        """
        risk = payload.get("risk_score", payload.get("risk", 0.0))
        name = str(payload.get("merchant_name") or merchant_name or "Unknown")
        raw_id = str(payload.get("merchant_id_hash") or payload.get("merchant_id") or "")
        return {
            "merchant_known": True,
            "merchant_source": source,
            # Empty stays empty: hashing "" would produce a real-looking digest
            # for "we have no id", which is worse than an obviously absent value.
            "merchant_id_hash": hash_merchant_id(raw_id) if raw_id else "",
            "merchant_name": name,
            "merchant_hash": hash_merchant_id(name),
            "merchant_category": str(payload.get("category", "UNKNOWN")).upper(),
            "merchant_risk_score": float(risk or 0.0),
            "receiver_blacklisted": bool(payload.get("blacklisted", False)),
        }

    @staticmethod
    def _unknown(merchant_name: Optional[str]) -> Dict[str, Any]:
        name = str(merchant_name or "Unknown")
        return {
            "merchant_known": False,
            "merchant_source": "DEFAULT_UNKNOWN",
            "merchant_id_hash": "",
            "merchant_name": name,
            "merchant_hash": hash_merchant_id(name),
            "merchant_category": "UNKNOWN",
            "merchant_risk_score": 0.0,
            "receiver_blacklisted": False,
        }

    @staticmethod
    def merge_into_network_features(
        network_features: Dict[str, Any], merchant: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Fold the merchant lookup into the graph-derived network features.

        Risk is combined pessimistically — ``max`` for the score, ``or`` for the
        blacklist flag. The two sources are independent evidence, so a merchant
        blacklisted in ``merchant_profiles`` but absent from the graph must still
        be treated as blacklisted (and vice versa), and the fallback graph must
        never be able to *lower* a known risk.
        """
        merged = dict(network_features)
        merged["merchant_risk_score"] = max(
            float(merged.get("merchant_risk_score", 0.0) or 0.0),
            float(merchant.get("merchant_risk_score", 0.0) or 0.0),
        )
        merged["receiver_blacklisted"] = bool(
            merged.get("receiver_blacklisted", False)
        ) or bool(merchant.get("receiver_blacklisted", False))
        merged["merchant_known"] = bool(merchant.get("merchant_known", False))
        merged["merchant_source"] = merchant.get("merchant_source", "DEFAULT_UNKNOWN")
        merged["merchant_id_hash"] = merchant.get("merchant_id_hash", "")
        merged["resolved_merchant_name"] = merchant.get("merchant_name", "Unknown")
        merged["resolved_merchant_category"] = merchant.get("merchant_category", "UNKNOWN")
        return merged
