"""
FIGMENT Services — Behavioural baseline cache.

Owns the Redis key schema for a user's live behavioural state, the rehydration
path that repopulates it from MongoDB once a TTL expires, and the ALLOW-only
update rules. Keeping all of this in one module means the key names, TTLs,
hashing and pruning limits are defined exactly once.

Two invariants this module exists to protect:

**Privacy.** Device identifiers, receiver VPAs and merchant identifiers are
SHA-256 hashed with domain separation before they are written to any cache
entry. Raw identifiers survive only in the transaction history collection.

**Learning only from ALLOW.** A challenged transaction must not teach the
system that its device/receiver/merchant is trusted, and a blocked one must
leave no trace in the baseline at all. ``record_allow`` is therefore the only
method that mutates trusted state; ``record_challenge`` is the deliberate
no-op hook for a future step-up-verification workflow.

**Cache expiry must not look like a new user.** If the Redis baseline simply
vanished at TTL, every merchant would read as unknown and every device as new,
so a returning user would be scored as if they had never transacted. The
rehydration path below rebuilds the cache from ``user_baselines`` (and failing
that, from ``user_profiles``) before the features are computed.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.transaction import InteractionInfo, TransactionRequest
from app.utils.background import spawn
from app.utils.hashing import (
    hash_device_id,
    hash_merchant_id,
    hash_phone_number,
    hash_receiver_id,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

# A month of behavioural memory; long enough that an ordinary user never falls
# out of cache between payments, short enough that stale state self-heals.
BASELINE_TTL_SECONDS = 30 * 24 * 3600
COUNTER_1H_TTL_SECONDS = 3600
COUNTER_24H_TTL_SECONDS = 24 * 3600

# Retention limits per user, applied most-recent-first.
MAX_TRUSTED_MERCHANTS = 20
MAX_TRUSTED_RECEIVERS = 20
MAX_TRUSTED_DEVICES = 10
MAX_TRUSTED_LOCATIONS = 10


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode(payload: Optional[str], default: Any, user_id: str) -> Any:
    """Parse a JSON cache payload, treating corruption as a miss."""
    if not payload:
        return default
    try:
        return json.loads(payload)
    except (TypeError, ValueError):
        logger.warning("Ignoring malformed cache payload for user %s", user_id)
        return default


def _as_map(value: Any) -> Dict[str, Any]:
    """Normalise a trusted-entity payload to ``{key: metadata}``.

    v1.2 stores these as maps so each entry can carry visit counts and
    timestamps, but a cache populated by an earlier build holds a bare list of
    hashes. Both must keep working during a rolling upgrade, and ``in`` behaves
    identically against either once normalised.
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return {str(item): {} for item in value if item}
    return {}


def _prune(entries: Dict[str, Any], limit: int) -> Dict[str, Any]:
    """Keep the ``limit`` most recently seen entries."""
    if len(entries) <= limit:
        return entries
    ordered = sorted(
        entries.items(),
        key=lambda item: str((item[1] or {}).get("last_seen") or ""),
        reverse=True,
    )
    return dict(ordered[:limit])


class BaselineCacheService:
    """Read/write access to the per-user behavioural cache."""

    def __init__(self, cache, baseline_repo, user_repo, contact_repo):
        self.cache = cache
        self.baseline_repo = baseline_repo
        self.user_repo = user_repo
        self.contact_repo = contact_repo

    # ── Key schema ─────────────────────────────────────────────
    @staticmethod
    def keys(user_id: str) -> Dict[str, str]:
        return {
            "baseline": f"user:{user_id}:baseline",
            "merchants": f"user:{user_id}:merchants",
            "receivers": f"user:{user_id}:receivers",
            "devices": f"user:{user_id}:devices",
            "locations": f"user:{user_id}:locations",
            "contacts": f"user:{user_id}:contacts",
            "count_1h": f"txn:{user_id}:1h_count",
            "count_24h": f"txn:{user_id}:24h_count",
            "legacy_baseline": f"baseline:{user_id}",
        }

    # ── Read path ──────────────────────────────────────────────
    async def load(self, user_id: str) -> Dict[str, Any]:
        """Return the cache data needed for feature extraction.

        Every key is fetched in a single round trip. On a baseline miss the
        state is rehydrated from MongoDB and written back to Redis, so the
        current request is scored against the user's real history rather than
        against defaults.
        """
        keys = self.keys(user_id)
        order = [
            "baseline", "merchants", "receivers", "devices",
            "locations", "contacts", "count_1h", "count_24h",
        ]
        values = await self.cache.mget([keys[name] for name in order])
        raw = dict(zip(order, values))

        if not raw["baseline"]:
            # Compatibility with the pre-v1.2 key name during a rolling upgrade.
            raw["baseline"] = await self.cache.get(keys["legacy_baseline"])

        baseline = _decode(raw["baseline"], {}, user_id)
        trusted = {
            "trusted_merchants": _as_map(_decode(raw["merchants"], None, user_id)),
            "trusted_receivers": _as_map(_decode(raw["receivers"], None, user_id)),
            "trusted_devices": _as_map(_decode(raw["devices"], None, user_id)),
            "trusted_locations": _as_map(_decode(raw["locations"], None, user_id)),
        }
        present = {
            name: raw[short] is not None
            for name, short in (
                ("trusted_merchants", "merchants"), ("trusted_receivers", "receivers"),
                ("trusted_devices", "devices"), ("trusted_locations", "locations"),
            )
        }
        contacts = _as_map(_decode(raw["contacts"], None, user_id))
        contacts_cached = raw["contacts"] is not None

        rehydrated = False
        if not baseline or not any(present.values()):
            restored = await self._rehydrate(user_id)
            if restored is not None:
                rehydrated = True
                baseline = baseline or restored["baseline"]
                for field, entries in restored["trusted"].items():
                    if not present.get(field) and entries:
                        trusted[field] = entries
                        present[field] = True

        if not contacts_cached:
            restored_contacts = await self._rehydrate_contacts(user_id)
            # `is not None` rather than truthiness: an authoritative empty book
            # is a known answer, a failed read is not.
            contacts_cached = restored_contacts is not None
            contacts = restored_contacts or {}

        cache_data: Dict[str, Any] = {
            "transaction_count_1h": int(raw["count_1h"]) if raw["count_1h"] else 0,
            "transaction_count_24h": int(raw["count_24h"]) if raw["count_24h"] else 0,
            **baseline,
        }
        # Only expose a trusted collection when we actually have one: the
        # feature extractor falls back to the raw (unhashed) profile lists when
        # a key is absent, and that fallback must stay reachable.
        for field, entries in trusted.items():
            if present.get(field):
                cache_data[field] = entries

        cache_data["saved_contacts"] = contacts
        cache_data["contacts_known"] = contacts_cached
        cache_data["baseline_cache_hit"] = bool(raw["baseline"])
        cache_data["baseline_rehydrated"] = rehydrated
        return cache_data

    async def _rehydrate(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Rebuild cache state from MongoDB and write it back to Redis.

        Returns the restored state so the in-flight request can use it
        immediately; the Redis write-back is fire-and-forget because the
        response must not wait on it.
        """
        try:
            document = await self.baseline_repo.load(user_id)
        except Exception as exc:
            logger.warning("Baseline rehydration read failed for %s: %s", user_id, exc)
            return None

        if document:
            baseline = document.get("baseline") or {}
            trusted = {
                field: _as_map(document.get(field))
                for field in (
                    "trusted_merchants", "trusted_receivers",
                    "trusted_devices", "trusted_locations",
                )
            }
        else:
            derived = await self._derive_from_profile(user_id)
            if derived is None:
                return None
            baseline, trusted = derived

        restored = {"baseline": baseline, "trusted": trusted}
        spawn(self._write_back(user_id, baseline, trusted), name=f"baseline_writeback:{user_id}")
        logger.info("Rehydrated behavioural baseline for %s from MongoDB.", user_id)
        return restored

    async def _derive_from_profile(
        self, user_id: str
    ) -> Optional[Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]]:
        """Seed a cache entry from a bootstrapped profile that has no baseline yet.

        This is the "MongoDB" step of the merchant/device/receiver lookup order:
        a user loaded by the bootstrap script has raw identifier lists on their
        profile but has never transacted, so there is no ``user_baselines``
        document to restore.
        """
        try:
            profile = await self.user_repo.get_user(user_id)
        except Exception as exc:
            logger.warning("Profile-derived rehydration failed for %s: %s", user_id, exc)
            return None
        if profile is None:
            return None

        stamp = _now_iso()
        baseline = {
            "transaction_count": int(profile.total_transactions or 0),
            "avg_amount_30d": float(profile.average_amount or 500.0),
            "avg_transaction_amount": float(profile.average_amount or 500.0),
            "source": "profile",
        }
        trusted = {
            "trusted_merchants": {
                hash_merchant_id(name): {"visit_count": 1, "last_seen": stamp}
                for name in (profile.favorite_merchants or []) if name
            },
            "trusted_receivers": {
                hash_receiver_id(vpa): {
                    "transaction_count": 1, "trusted": True,
                    "first_seen": stamp, "last_seen": stamp,
                }
                for vpa in (profile.favorite_receivers or []) if vpa
            },
            "trusted_devices": {
                hash_device_id(device): {"first_seen": stamp, "last_seen": stamp}
                for device in (profile.known_devices or []) if device
            },
            "trusted_locations": {
                city: {"visit_count": 1, "last_seen": stamp}
                for city in {profile.home_city, profile.last_city}
                if city and city != "Unknown"
            },
        }
        return baseline, trusted

    async def _rehydrate_contacts(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Load the saved-contact book from MongoDB and cache it.

        Returns ``None`` when the read failed and a dict — possibly empty — when
        it succeeded. The caller needs that distinction: an authoritative empty
        book means "this user has no contacts", while a failed read means "we do
        not know", and only the second should suppress the contact signal
        entirely.

        An empty book is cached. Skipping the write for a user with no contacts
        meant every request re-queried MongoDB forever — an extra round trip on a
        path with a 10 ms budget, for a question already answered. It changes no
        decision: the contact rule gates on ``contact_book_size > 0``, so an
        empty book still produces no rule bonus, it just stops producing it
        expensively. ``add_contact`` rewrites this key with the full merged book,
        so the negative entry is replaced the moment a first contact appears.
        """
        try:
            contacts = await self.contact_repo.get_contacts(user_id)
        except Exception as exc:
            # A failed read is deliberately not cached — that would turn a
            # transient MongoDB blip into 30 days of "this user has no contacts".
            logger.warning("Contact rehydration failed for %s: %s", user_id, exc)
            return None
        spawn(
            self.cache.set(
                self.keys(user_id)["contacts"],
                json.dumps(contacts),
                BASELINE_TTL_SECONDS,
            ),
            name=f"contacts_writeback:{user_id}",
        )
        return contacts

    async def _write_back(
        self, user_id: str, baseline: Dict[str, Any], trusted: Dict[str, Any]
    ) -> None:
        """Repopulate Redis after a rehydration."""
        try:
            keys = self.keys(user_id)
            payload = {keys["baseline"]: json.dumps(baseline)}
            for field, short in (
                ("trusted_merchants", "merchants"), ("trusted_receivers", "receivers"),
                ("trusted_devices", "devices"), ("trusted_locations", "locations"),
            ):
                payload[keys[short]] = json.dumps(trusted.get(field) or {})
            await self.cache.mset(payload, BASELINE_TTL_SECONDS)
        except Exception as exc:
            logger.warning("Baseline cache write-back failed for %s: %s", user_id, exc)

    # ── Contact intelligence ───────────────────────────────────
    @staticmethod
    def resolve_contact_status(
        transaction: TransactionRequest, cache_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Decide whether the receiver is a saved contact.

        An explicit client hint wins, because the UPI app can read the real
        address book and FIGMENT can only infer from payment history. When no
        hint is supplied we fall back to the inferred contact book, and when we
        have no contact book at all the status is ``None`` — genuinely unknown,
        which the rule engine treats as "no signal" rather than "not a contact".
        """
        receiver_hash = hash_receiver_id(transaction.receiver_vpa)
        phone_hash = (
            hash_phone_number(transaction.receiver_phone)
            if transaction.receiver_phone else None
        )
        contacts = cache_data.get("saved_contacts") or {}

        if transaction.receiver_in_contacts is not None:
            in_contacts: Optional[bool] = bool(transaction.receiver_in_contacts)
            source = "CLIENT_HINT"
        elif not cache_data.get("contacts_known"):
            in_contacts, source = None, "UNKNOWN"
        else:
            in_contacts = receiver_hash in contacts or (
                phone_hash is not None and phone_hash in contacts
            )
            source = "INFERRED"

        return {
            "receiver_in_contacts": in_contacts,
            "contact_source": source,
            "contact_book_size": len(contacts),
            "receiver_hash": receiver_hash,
            "receiver_phone_hash": phone_hash,
        }

    # ── Write path ─────────────────────────────────────────────
    async def record_allow(self, transaction: TransactionRequest) -> None:
        """Update the cached baseline and trusted entities after an ALLOW.

        Redis is updated immediately (the next transaction must see it) and the
        same state is persisted to MongoDB so it survives a TTL expiry or a
        Redis restart.
        """
        user_id = transaction.user_id
        keys = self.keys(user_id)
        order = ["baseline", "merchants", "receivers", "devices", "locations"]
        values = await self.cache.mget([keys[name] for name in order])
        raw = dict(zip(order, values))

        baseline = _decode(raw["baseline"], {}, user_id)
        merchants = _as_map(_decode(raw["merchants"], {}, user_id))
        receivers = _as_map(_decode(raw["receivers"], {}, user_id))
        devices = _as_map(_decode(raw["devices"], {}, user_id))
        locations = _as_map(_decode(raw["locations"], {}, user_id))

        stamp = _now_iso()
        interaction = transaction.interaction or InteractionInfo()
        count = int(baseline.get("transaction_count", 0) or 0)

        def rolling(name: str, value: float) -> float:
            prior = float(baseline.get(name, value) or 0.0)
            return round((prior * count + value) / (count + 1), 2)

        hours = dict(baseline.get("common_transaction_hours") or {})
        hour_key = str(transaction.timestamp.hour)
        hours[hour_key] = int(hours.get(hour_key, 0)) + 1

        baseline.update({
            "transaction_count": count + 1,
            # Both the v1.2 names and their pre-v1.2 aliases are written so a
            # request served mid-deploy reads a populated baseline either way.
            "avg_amount_30d": rolling("avg_amount_30d", transaction.amount),
            "avg_transaction_amount": rolling("avg_transaction_amount", transaction.amount),
            "avg_confirmation_dwell_time_ms": rolling(
                "avg_confirmation_dwell_time_ms", interaction.confirmation_dwell_time_ms
            ),
            "avg_confirmation_time_ms": rolling(
                "avg_confirmation_time_ms", interaction.confirmation_dwell_time_ms
            ),
            "avg_amount_entry_duration_ms": rolling(
                "avg_amount_entry_duration_ms", interaction.amount_entry_duration_ms
            ),
            "avg_amount_entry_time_ms": rolling(
                "avg_amount_entry_time_ms", interaction.amount_entry_duration_ms
            ),
            "common_transaction_hours": hours,
            "transaction_frequency": rolling("transaction_frequency", 1.0),
            "avg_transactions_per_day": rolling("avg_transactions_per_day", 1.0),
            "last_transaction_timestamp": transaction.timestamp.isoformat(),
        })

        merchant_hash = hash_merchant_id(transaction.merchant_name)
        entry = dict(merchants.get(merchant_hash) or {})
        visits = int(entry.get("visit_count", 0)) + 1
        prior_spend = float(entry.get("average_spend", transaction.amount) or 0.0)
        merchants[merchant_hash] = {
            "visit_count": visits,
            "average_spend": round(
                (prior_spend * (visits - 1) + transaction.amount) / visits, 2
            ),
            "last_seen": stamp,
        }

        receiver_hash = hash_receiver_id(transaction.receiver_vpa)
        entry = dict(receivers.get(receiver_hash) or {})
        txns = int(entry.get("transaction_count", 0)) + 1
        prior_amount = float(entry.get("average_amount", transaction.amount) or 0.0)
        receivers[receiver_hash] = {
            "transaction_count": txns,
            "average_amount": round(
                (prior_amount * (txns - 1) + transaction.amount) / txns, 2
            ),
            "first_seen": entry.get("first_seen", stamp),
            "last_seen": stamp,
            "trusted": True,
        }

        device_hash = hash_device_id(transaction.device.device_id)
        entry = dict(devices.get(device_hash) or {})
        devices[device_hash] = {
            "first_seen": entry.get("first_seen", stamp),
            "last_seen": stamp,
        }

        city = transaction.location.city
        if city and city != "Unknown":
            entry = dict(locations.get(city) or {})
            locations[city] = {
                "visit_count": int(entry.get("visit_count", 0)) + 1,
                "last_seen": stamp,
                "lat": transaction.location.lat,
                "lon": transaction.location.lon,
            }

        merchants = _prune(merchants, MAX_TRUSTED_MERCHANTS)
        receivers = _prune(receivers, MAX_TRUSTED_RECEIVERS)
        devices = _prune(devices, MAX_TRUSTED_DEVICES)
        locations = _prune(locations, MAX_TRUSTED_LOCATIONS)

        await self.cache.mset({
            keys["baseline"]: json.dumps(baseline),
            keys["merchants"]: json.dumps(merchants),
            keys["receivers"]: json.dumps(receivers),
            keys["devices"]: json.dumps(devices),
            keys["locations"]: json.dumps(locations),
        }, BASELINE_TTL_SECONDS)

        trusted = {
            "trusted_merchants": merchants, "trusted_receivers": receivers,
            "trusted_devices": devices, "trusted_locations": locations,
        }
        try:
            await self.baseline_repo.save(user_id, baseline, trusted)
        except Exception as exc:
            logger.warning("Durable baseline persist failed for %s: %s", user_id, exc)

    async def record_challenge(self, transaction: TransactionRequest) -> None:
        """Hook for CHALLENGE outcomes — deliberately does not update the baseline.

        A challenged payment is unproven: learning from it would let an attacker
        legitimise a new device simply by surviving a step-up prompt. When a
        verification workflow later confirms the payment it should replay it
        through ``record_allow``.
        """
        logger.info(
            "CHALLENGE for %s on transaction %s — baseline intentionally unchanged.",
            transaction.user_id, transaction.transaction_id,
        )

    async def touch_counters(self, transaction: TransactionRequest) -> None:
        """Advance the 1-hour and 24-hour velocity windows.

        Called only from the ALLOW branch. An earlier version ran this for every
        decision, on the reasoning that "velocity is a property of attempts, not
        of approvals" — which is sound fraud logic but contradicts §9, because
        these counters are read back as ``transaction_count_1h`` and
        ``transaction_count_24h``, two of the 21 Behavior features. Advancing
        them on a BLOCK *is* a baseline update, and §9 says a blocked
        transaction must never produce one.

        The two ``txn:{user}:last_city`` / ``last_device`` markers this method
        used to write have been removed: nothing in the codebase read them, so
        they were two Redis writes per transaction with a 30-day TTL and no
        consumer. Trusted-location and trusted-device state lives in
        ``user:{user}:locations`` / ``:devices``, which is what the feature
        extractor actually reads.
        """
        keys = self.keys(transaction.user_id)
        await asyncio.gather(
            self.cache.incr_with_ttl(keys["count_1h"], COUNTER_1H_TTL_SECONDS),
            self.cache.incr_with_ttl(keys["count_24h"], COUNTER_24H_TTL_SECONDS),
        )
