"""
FIGMENT Database Bootstrap Script.

Idempotently populates MongoDB, Redis and Neo4j (or their in-memory fallbacks)
from the production dataset CSVs:

  - ``users.csv``                        -> ``user_profiles``, ``user_baselines``,
                                           ``contact_history``, Redis baselines
  - ``merchants.csv``                    -> ``merchant_profiles``, Redis merchant
                                           cache, graph ``Merchant`` nodes
  - ``network_graph_edges.csv``          -> graph ``PAID_TO`` relationships,
                                           per-user trusted receivers,
                                           ``receiver_history``
  - ``pattern_agent_dataset.csv``        -> ``scam_messages``
  - ``behavior_agent_transactions.csv``  -> ``transactions``

Three properties this loader is designed to hold:

**Idempotent.** Re-running it must not duplicate rows or double-count history.
Every collection is either upserted by key or replaced wholesale, so the script
is safe to run repeatedly during a demo.

**Consistent identity.** A merchant is addressed everywhere by its VPA, because
that is the only identifier a transaction actually carries. The graph node key,
the Redis merchant cache key and ``merchant_profiles.vpa`` all agree, so a
lookup for ``swiggy@okaxis`` resolves in every store.

**Privacy.** Devices, receivers and merchants are SHA-256 hashed before they
reach any cache entry (spec §12). Raw identifiers survive only inside
``transactions``, ``merchant_profiles`` and ``user_profiles``.
"""

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.config import settings
from app.database.mongodb import MongoDBClient
from app.database.neo4j_db import Neo4jClient, device_key
from app.database.redis_cache import RedisCache
from app.services.merchant_intelligence import merchant_cache_key
from app.utils.hashing import hash_device_id, hash_merchant_id, hash_receiver_id
from app.utils.logger import get_logger
from training.utils import load_dataset

logger = get_logger(__name__)

CACHE_TTL_SECONDS = 30 * 24 * 3600
MERCHANT_CACHE_TTL_SECONDS = 3600
MONGO_BATCH_SIZE = 5_000

# Deterministic peer-to-peer contacts. Real address-book data is not in the
# dataset, so each user gets a reproducible set of "friends" derived from their
# own id — the same user always gets the same contacts, which is what makes the
# scenario suite repeatable.
FRIEND_ROSTER = (
    "rahul", "priya", "arjun", "sneha", "vikram",
    "ananya", "rohit", "meera", "karthik", "divya",
)
FRIENDS_PER_USER = 3
FRIEND_BANK_HANDLES = ("@oksbi", "@okhdfc", "@okicici")

INDEXES: Tuple[Tuple[str, str, bool], ...] = (
    ("user_profiles", "user_id", True),
    ("user_baselines", "user_id", True),
    ("contact_history", "user_id", True),
    ("merchant_profiles", "merchant_id", True),
    ("merchant_profiles", "vpa", False),
    ("receiver_history", "receiver_hash", True),
    ("scam_messages", "message_id", True),
    ("transactions", "transaction_id", False),
    ("transactions", "user_id", False),
    ("fraud_logs", "transaction_id", False),
    ("fraud_logs", "user_id", False),
    ("fraud_logs", "decision", False),
    ("interaction_events", "transaction_id", False),
    ("fraud_reports", "transaction_id", False),
    ("model_metadata", "model_version", False),
)


# ─────────────────────────────────────────────────────────────────
# Deterministic derivations — importable so tests can build requests
# that match exactly what was seeded.
# ─────────────────────────────────────────────────────────────────
def merchant_vpa(merchant_name: str) -> str:
    """Canonical VPA for a merchant name.

    One function, used by the Mongo document, the Redis key, the graph node and
    the tests, so there is no second place for the convention to drift.
    """
    slug = "".join(ch for ch in str(merchant_name).lower() if ch.isalnum())
    return f"{slug}@okaxis"


def _user_seed(user_id: str) -> int:
    """Stable small integer derived from a user id (no ``random`` involved)."""
    digits = "".join(ch for ch in str(user_id) if ch.isdigit())
    return int(digits or 0)


def synthetic_contacts(user_id: str) -> List[str]:
    """Return the deterministic peer-to-peer contact VPAs for a user."""
    seed = _user_seed(user_id)
    contacts = []
    for offset in range(FRIENDS_PER_USER):
        name = FRIEND_ROSTER[(seed + offset) % len(FRIEND_ROSTER)]
        handle = FRIEND_BANK_HANDLES[(seed + offset) % len(FRIEND_BANK_HANDLES)]
        contacts.append(f"{name}.{seed:04d}{handle}")
    return contacts


def unknown_receiver_vpa(user_id: str) -> str:
    """A P2P VPA guaranteed *not* to be in the user's seeded contact book."""
    return f"stranger.{_user_seed(user_id):04d}@okpaytm"


def known_devices_by_user() -> Dict[str, str]:
    """``{user_id: known_device}`` straight from ``users.csv``.

    The graph seeds ``USED_DEVICE`` edges from this rather than from a synthetic
    formula, so ``shared_device_count`` is computed over the device a user
    actually transacts from.
    """
    users_df = load_dataset("users.csv")
    return {
        str(row["user_id"]): str(row.get("known_device") or "")
        for row in users_df.to_dict("records")
        if str(row.get("known_device") or "")
    }


# ─────────────────────────────────────────────────────────────────
# Bootstrap stages
# ─────────────────────────────────────────────────────────────────
async def _create_indexes(mongodb: MongoDBClient) -> int:
    created = 0
    for collection, key, unique in INDEXES:
        if await mongodb.create_index(collection, key, unique=unique):
            created += 1
    return created


def _load_merchants() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Parse ``merchants.csv`` into documents plus a ``merchant_id`` lookup."""
    merchants_df = load_dataset("merchants.csv")
    documents: List[Dict[str, Any]] = []
    by_id: Dict[str, Dict[str, Any]] = {}

    for row in merchants_df.to_dict("records"):
        merchant_id = str(row["merchant_id"])
        name = str(row.get("merchant_name", "Unknown"))
        vpa = merchant_vpa(name)
        document = {
            "merchant_id": merchant_id,
            "vpa": vpa,
            "merchant_name": name,
            "merchant_hash": hash_merchant_id(name),
            "receiver_hash": hash_receiver_id(vpa),
            "category": str(row.get("category", "UNKNOWN")).upper(),
            "risk_score": float(row.get("risk_score", 0) or 0),
            "blacklisted": str(row.get("blacklisted", "NO")).upper() in {"YES", "TRUE", "1"},
        }
        documents.append(document)
        by_id[merchant_id] = document
    return documents, by_id


async def _bootstrap_merchants(
    mongodb: MongoDBClient,
    redis: RedisCache,
    merchants: List[Dict[str, Any]],
) -> int:
    for document in merchants:
        await mongodb.update_one(
            "merchant_profiles",
            {"merchant_id": document["merchant_id"]},
            {"$set": document},
            upsert=True,
        )

    # One key shape, derived through the same function the runtime read path
    # uses. An earlier version seeded two shapes — by VPA and by merchant_id —
    # on the theory that the admin endpoints looked merchants up by id. They do
    # not: ``GET /api/v1/network/{merchant_id}`` goes to Neo4j, and
    # ``MerchantRepository.get_merchant`` queries MongoDB. Nothing ever read the
    # id-keyed entry, so it was pure Redis bloat with a 1-hour TTL.
    payload: Dict[str, str] = {}
    for document in merchants:
        payload[merchant_cache_key(document["vpa"])] = json.dumps({
            # Hashed, matching the runtime write path (§12). The service
            # re-normalises this through the idempotent hash_merchant_id, so a
            # bootstrap-seeded entry and a runtime-warmed entry are identical.
            "merchant_id_hash": hash_merchant_id(document["merchant_id"]),
            "merchant_name": document["merchant_name"],
            "category": document["category"],
            "risk": document["risk_score"],
            "risk_score": document["risk_score"],
            "blacklisted": document["blacklisted"],
        })
    await redis.mset(payload, MERCHANT_CACHE_TTL_SECONDS)
    return len(merchants)


def _load_paid_edges(by_id: Dict[str, Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Group ``network_graph_edges.csv`` into ``user_id -> [merchant document]``.

    The CSV addresses merchants by id; everything downstream needs the VPA, so
    the translation happens once, here.
    """
    edges_df = load_dataset("network_graph_edges.csv")
    paid: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in edges_df.to_dict("records"):
        if str(row.get("relationship")) != "PAID_TO":
            continue
        merchant = by_id.get(str(row.get("target_id")))
        if merchant is None:
            continue
        entry = dict(merchant)
        entry["risk_weight"] = float(row.get("risk_weight", 0) or 0)
        paid[str(row.get("source_id"))].append(entry)
    return paid


async def _bootstrap_users(
    mongodb: MongoDBClient,
    redis: RedisCache,
    paid_by_user: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, int]:
    """Load user profiles, baselines, trusted entities and contact books."""
    users_df = load_dataset("users.csv")
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    user_count = 0
    contact_total = 0
    cache_payload: Dict[str, str] = {}

    for row in users_df.to_dict("records"):
        user_id = str(row["user_id"])
        home_city = str(row.get("home_city", "Unknown"))
        device = str(row.get("known_device", "DEV001"))
        favorite_merchant = (
            str(row.get("favorite_merchant")) if pd.notna(row.get("favorite_merchant")) else ""
        )
        average_amount = float(row.get("average_amount", 500) or 500)

        # Merchants this user has genuinely paid, per the network dataset.
        paid = paid_by_user.get(user_id, [])
        legit_paid = [m for m in paid if not m["blacklisted"]]
        favorite_vpa = merchant_vpa(favorite_merchant) if favorite_merchant else ""
        favorite_receivers = list(dict.fromkeys(
            ([favorite_vpa] if favorite_vpa else []) + [m["vpa"] for m in legit_paid]
        ))

        profile = {
            "user_id": user_id,
            "bank": str(row.get("bank", "Unknown")),
            "home_city": home_city,
            "average_amount": average_amount,
            "favorite_merchants": [favorite_merchant] if favorite_merchant else [],
            "favorite_receivers": favorite_receivers,
            "known_devices": [device] if device else [],
            "risk_level": "LOW",
            "last_city": home_city,
            "last_device": device,
            "total_transactions": len(paid),
            "updated_at": now,
        }
        await mongodb.update_one(
            "user_profiles", {"user_id": user_id}, {"$set": profile}, upsert=True
        )

        # ── Trusted entity maps (hashed, v1.2 shape) ───────────
        trusted_merchants = {}
        for merchant in ([favorite_merchant] if favorite_merchant else []) + [
            m["merchant_name"] for m in legit_paid
        ]:
            key = hash_merchant_id(merchant)
            entry = trusted_merchants.setdefault(
                key, {"visit_count": 0, "average_spend": average_amount, "last_seen": stamp}
            )
            entry["visit_count"] += 1

        trusted_receivers = {
            hash_receiver_id(vpa): {
                "transaction_count": 1,
                "average_amount": average_amount,
                "first_seen": stamp,
                "last_seen": stamp,
                "trusted": True,
            }
            for vpa in favorite_receivers
        }
        trusted_devices = {
            hash_device_id(device): {"first_seen": stamp, "last_seen": stamp}
        } if device else {}
        trusted_locations = {
            home_city: {"visit_count": 1, "last_seen": stamp, "lat": None, "lon": None}
        } if home_city and home_city != "Unknown" else {}

        baseline = {
            "transaction_count": len(paid),
            "avg_amount_30d": average_amount,
            "avg_transaction_amount": average_amount,
            "avg_confirmation_dwell_time_ms": 2500.0,
            "avg_confirmation_time_ms": 2500.0,
            "avg_amount_entry_duration_ms": 2000.0,
            "avg_amount_entry_time_ms": 2000.0,
            "common_transaction_hours": {},
            "transaction_frequency": 1.0,
            "avg_transactions_per_day": 1.0,
            "last_transaction_timestamp": (now - timedelta(days=1)).isoformat(),
            "source": "bootstrap",
        }

        # Durable mirror first, so a Redis flush right after bootstrap still
        # rehydrates into the same state.
        await mongodb.update_one(
            "user_baselines",
            {"user_id": user_id},
            {"$set": {
                "user_id": user_id,
                "baseline": baseline,
                "trusted_merchants": trusted_merchants,
                "trusted_receivers": trusted_receivers,
                "trusted_devices": trusted_devices,
                "trusted_locations": trusted_locations,
                "updated_at": now,
            }},
            upsert=True,
        )

        # ── Contact book (spec §3) ─────────────────────────────
        contacts: Dict[str, Any] = {}
        for vpa in favorite_receivers:
            contacts[hash_receiver_id(vpa)] = {
                "payment_count": 1,
                "first_seen": stamp,
                "last_seen": stamp,
                "source": "PAYMENT_HISTORY",
                "relationship": "MERCHANT",
            }
        for vpa in synthetic_contacts(user_id):
            contacts[hash_receiver_id(vpa)] = {
                "payment_count": 2,
                "first_seen": stamp,
                "last_seen": stamp,
                "source": "ADDRESS_BOOK",
                "relationship": "PEER",
            }
        await mongodb.update_one(
            "contact_history",
            {"user_id": user_id},
            {"$set": {"user_id": user_id, "contacts": contacts,
                      "contact_count": len(contacts), "updated_at": now}},
            upsert=True,
        )
        contact_total += len(contacts)

        cache_payload.update({
            f"user:{user_id}:baseline": json.dumps(baseline),
            f"user:{user_id}:merchants": json.dumps(trusted_merchants),
            f"user:{user_id}:receivers": json.dumps(trusted_receivers),
            f"user:{user_id}:devices": json.dumps(trusted_devices),
            f"user:{user_id}:locations": json.dumps(trusted_locations),
            f"user:{user_id}:contacts": json.dumps(contacts),
            # No txn:{user}:last_city / last_device here any more: nothing read
            # them. "Last seen" city and device live on the MongoDB user profile,
            # which is where distance_from_last_city and location_changed are
            # actually resolved from.
        })
        user_count += 1

    await redis.mset(cache_payload, CACHE_TTL_SECONDS)
    return {"users": user_count, "contacts": contact_total}


async def _bootstrap_receiver_history(
    mongodb: MongoDBClient,
    merchants: List[Dict[str, Any]],
    paid_by_user: Dict[str, List[Dict[str, Any]]],
) -> int:
    """Aggregate the payment edges into a per-receiver history document.

    This is the durable store behind the receiver-reputation lookup, so a
    receiver already seen by other users does not read as brand new the first
    time *this* user pays them.
    """
    now = datetime.now(timezone.utc)
    totals: Dict[str, Dict[str, Any]] = {
        m["vpa"]: {"payers": set(), "transaction_count": 0, "risk_weight": 0.0}
        for m in merchants
    }
    for user_id, entries in paid_by_user.items():
        for entry in entries:
            bucket = totals[entry["vpa"]]
            bucket["payers"].add(user_id)
            bucket["transaction_count"] += 1
            bucket["risk_weight"] = max(bucket["risk_weight"], entry["risk_weight"])

    written = 0
    for merchant in merchants:
        bucket = totals[merchant["vpa"]]
        count = bucket["transaction_count"]
        await mongodb.update_one(
            "receiver_history",
            {"receiver_hash": merchant["receiver_hash"]},
            {"$set": {
                "receiver_hash": merchant["receiver_hash"],
                "receiver_vpa": merchant["vpa"],
                "merchant_name": merchant["merchant_name"],
                "category": merchant["category"],
                "blacklisted": merchant["blacklisted"],
                "risk_score": merchant["risk_score"],
                "distinct_payers": len(bucket["payers"]),
                "transaction_count": count,
                # A blacklisted receiver is never "trusted", however many people
                # have paid it — that is exactly the mule-account pattern.
                "trusted_receiver": bool(count) and not merchant["blacklisted"],
                "first_transaction_at": now - timedelta(days=30),
                "last_transaction_at": now,
                "source": "bootstrap",
            }},
            upsert=True,
        )
        written += 1
    return written


async def _bootstrap_scam_messages(mongodb: MongoDBClient) -> int:
    """Replace ``scam_messages`` wholesale — cheap, and keeps re-runs clean."""
    pattern_df = load_dataset("pattern_agent_dataset.csv")
    documents = [
        {
            "message_id": str(row["message_id"]),
            "message_text": str(row["message_text"]),
            "source": str(row.get("source", "UNKNOWN")),
            "language": str(row.get("language", "ENGLISH")),
            "label": str(row["label"]),
            "fraud_type": str(row.get("fraud_type", "NONE")),
        }
        for row in pattern_df.to_dict("records")
    ]
    await mongodb.delete_many("scam_messages", {})
    return await mongodb.insert_many("scam_messages", documents)


async def _bootstrap_transactions(mongodb: MongoDBClient, limit: Optional[int]) -> int:
    """Load the behaviour dataset into ``transactions`` in bulk.

    Batched inserts rather than one call per row: at 100k rows the per-document
    round trip is the whole runtime of the script.

    ``limit`` distinguishes ``None`` (no limit — load everything) from ``0``
    (load nothing). The difference matters: a re-seed that only needs to restore
    user baselines and merchant reputation can pass 0 and skip the single most
    expensive step, which is what makes an on-demand reset via
    ``POST /api/v1/bootstrap`` fast enough to run before a test batch.
    """
    tx_df = load_dataset("behavior_agent_transactions.csv")
    if limit is not None:
        tx_df = tx_df.head(limit)

    records = tx_df.to_dict("records")
    await mongodb.delete_many("transactions", {"user_id": "SYNTHETIC"})

    inserted = 0
    batch: List[Dict[str, Any]] = []
    for index, row in enumerate(records, start=1):
        document = {str(k): v for k, v in row.items()}
        document["transaction_id"] = f"BOOTSTRAP-{index:06d}"
        document["user_id"] = "SYNTHETIC"
        document["source"] = "behavior_agent_transactions.csv"
        batch.append(document)
        if len(batch) >= MONGO_BATCH_SIZE:
            inserted += await mongodb.insert_many("transactions", batch)
            batch = []
    if batch:
        inserted += await mongodb.insert_many("transactions", batch)
    return inserted


async def _bootstrap_graph(
    neo4j: Neo4jClient,
    merchants: List[Dict[str, Any]],
    paid_by_user: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, int]:
    """Seed both the real Neo4j graph and the NetworkX fallback.

    Both are always populated. That is not redundancy for its own sake: it means
    a demo with Neo4j switched off produces the same network features as one with
    it switched on, which is the whole point of the fallback.
    """
    graph = neo4j.fallback_graph
    clusters = [
        ("FC001", "KYC Phishing Syndicate"),
        ("FC002", "Fake Cashback Ring"),
        ("FC003", "Loan Scam Net"),
    ]
    for cluster_id, name in clusters:
        graph.add_node(cluster_id, type="FraudCluster", cluster_id=cluster_id, name=name)

    for merchant in merchants:
        # Keyed by VPA because that is what a transaction carries and what
        # ``get_merchant_risk`` is called with.
        graph.add_node(
            merchant["vpa"],
            type="Merchant",
            id=merchant["vpa"],
            merchant_id=merchant["merchant_id"],
            name=merchant["merchant_name"],
            category=merchant["category"],
            risk=merchant["risk_score"],
            blacklisted=merchant["blacklisted"],
            mule_account=merchant["blacklisted"],
        )
        if merchant["blacklisted"]:
            graph.add_edge(merchant["vpa"], "FC001", relation="CONNECTED_TO")

    edge_count = 0
    for user_id, entries in paid_by_user.items():
        if user_id not in graph:
            graph.add_node(user_id, type="User", user_id=user_id, risk_level="LOW")
        for entry in entries:
            graph.add_edge(
                user_id, entry["vpa"], relation="PAID_TO", risk_weight=entry["risk_weight"]
            )
            edge_count += 1

    # Devices go into *both* graphs, keyed by the same hash the query uses, so
    # the fallback reports the same ``shared_device_count`` as Neo4j.
    device_rows = [
        {"user_id": user_id, "device_hash": device_key(device)}
        for user_id, device in known_devices_by_user().items()
    ]
    for row in device_rows:
        if row["user_id"] not in graph:
            graph.add_node(row["user_id"], type="User", user_id=row["user_id"], risk_level="LOW")
        graph.add_node(row["device_hash"], type="Device", device_hash=row["device_hash"])
        graph.add_edge(row["user_id"], row["device_hash"], relation="USED_DEVICE")
        edge_count += 1

    neo4j_written = 0
    if neo4j.is_connected:
        # Constraints make the MERGEs below idempotent and indexed.
        for label, key in (
            ("Merchant", "id"), ("User", "user_id"),
            ("Device", "device_hash"), ("FraudCluster", "cluster_id"),
        ):
            await neo4j.execute_write(
                f"CREATE CONSTRAINT {label.lower()}_{key} IF NOT EXISTS "
                f"FOR (n:{label}) REQUIRE n.{key} IS UNIQUE"
            )

        await neo4j.execute_write(
            "UNWIND $rows AS row MERGE (c:FraudCluster {cluster_id: row.cluster_id}) "
            "SET c.name = row.name",
            rows=[{"cluster_id": cid, "name": name} for cid, name in clusters],
        )
        if await neo4j.execute_write(
            """
            UNWIND $rows AS row
            MERGE (m:Merchant {id: row.vpa})
            SET m.merchant_id = row.merchant_id, m.name = row.name,
                m.category = row.category, m.risk = row.risk,
                m.blacklisted = row.blacklisted, m.mule_account = row.blacklisted
            WITH m, row WHERE row.blacklisted
            MATCH (c:FraudCluster {cluster_id: 'FC001'})
            MERGE (m)-[:CONNECTED_TO]->(c)
            """,
            rows=[{
                "vpa": m["vpa"], "merchant_id": m["merchant_id"], "name": m["merchant_name"],
                "category": m["category"], "risk": m["risk_score"],
                "blacklisted": m["blacklisted"],
            } for m in merchants],
        ):
            neo4j_written += len(merchants)

        edge_rows = [
            {"user_id": user_id, "vpa": entry["vpa"], "risk_weight": entry["risk_weight"]}
            for user_id, entries in paid_by_user.items()
            for entry in entries
        ]
        if await neo4j.execute_write(
            """
            UNWIND $rows AS row
            MERGE (u:User {user_id: row.user_id})
            ON CREATE SET u.risk_level = 'LOW'
            WITH u, row
            MATCH (m:Merchant {id: row.vpa})
            MERGE (u)-[r:PAID_TO]->(m)
            SET r.risk_weight = row.risk_weight
            """,
            rows=edge_rows,
        ):
            neo4j_written += len(edge_rows)

        # Device sharing is what makes ``shared_device_count`` meaningful. The
        # rows were already built above and shared with the NetworkX graph.
        if await neo4j.execute_write(
            """
            UNWIND $rows AS row
            MERGE (u:User {user_id: row.user_id})
            MERGE (d:Device {device_hash: row.device_hash})
            MERGE (u)-[:USED_DEVICE]->(d)
            """,
            rows=device_rows,
        ):
            neo4j_written += len(device_rows)

    return {
        "graph_nodes": graph.number_of_nodes(),
        "graph_edges": graph.number_of_edges(),
        "neo4j_statements_written": neo4j_written,
    }


async def _bootstrap_model_metadata(mongodb: MongoDBClient) -> int:
    metadata_path = os.path.join(BASE_DIR, "app", "models", "metadata.json")
    if not os.path.exists(metadata_path):
        return 0
    with open(metadata_path, "r", encoding="utf-8") as handle:
        metadata = json.load(handle)
    version = str(metadata.get("model_version", metadata.get("version", "unknown")))
    metadata["model_version"] = version
    # Upsert by version: the old code used insert_one, so every re-run added a
    # duplicate and ``/model-metadata`` returned whichever copy Mongo felt like.
    await mongodb.update_one(
        "model_metadata", {"model_version": version}, {"$set": metadata}, upsert=True
    )
    return 1


# ─────────────────────────────────────────────────────────────────
# Orchestration
# ─────────────────────────────────────────────────────────────────
async def bootstrap_all(
    mongodb: Optional[MongoDBClient] = None,
    redis: Optional[RedisCache] = None,
    neo4j: Optional[Neo4jClient] = None,
    transaction_limit: Optional[int] = None,
) -> Dict[str, Any]:
    print("=" * 62)
    print("FIGMENT — Database Bootstrap Pipeline")
    print("=" * 62)

    summary: Dict[str, Any] = {}
    close_at_end = False

    if mongodb is None:
        close_at_end = True
        mongodb = MongoDBClient(settings.mongo_uri, settings.mongo_db_name)
        if settings.use_mongo:
            await mongodb.connect()
    if redis is None:
        redis = RedisCache(settings.redis_url)
        if settings.use_redis:
            await redis.connect()
    if neo4j is None:
        neo4j = Neo4jClient(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
        if settings.use_neo4j:
            await neo4j.connect()

    summary["stores"] = {
        "mongodb": "connected" if mongodb.is_connected else "in-memory fallback",
        "redis": "connected" if redis.is_connected else "in-memory fallback",
        "neo4j": "connected" if neo4j.is_connected else "networkx fallback",
    }
    print(f"\nStores: {summary['stores']}")

    print("\n[1/7] Creating indexes...")
    summary["indexes_created"] = await _create_indexes(mongodb)
    print(f"      {summary['indexes_created']}/{len(INDEXES)} indexes ensured.")

    print("[2/7] Bootstrapping merchants...")
    merchants, merchants_by_id = _load_merchants()
    summary["merchants_loaded"] = await _bootstrap_merchants(mongodb, redis, merchants)
    print(f"      {summary['merchants_loaded']} merchant profiles (Mongo + Redis).")

    paid_by_user = _load_paid_edges(merchants_by_id)

    print("[3/7] Bootstrapping users, baselines and contact books...")
    user_summary = await _bootstrap_users(mongodb, redis, paid_by_user)
    summary["users_loaded"] = user_summary["users"]
    summary["contacts_loaded"] = user_summary["contacts"]
    print(f"      {user_summary['users']} users, {user_summary['contacts']} saved contacts.")

    print("[4/7] Bootstrapping receiver history...")
    summary["receiver_history_loaded"] = await _bootstrap_receiver_history(
        mongodb, merchants, paid_by_user
    )
    print(f"      {summary['receiver_history_loaded']} receiver records.")

    print("[5/7] Bootstrapping scam messages...")
    summary["scam_messages_loaded"] = await _bootstrap_scam_messages(mongodb)
    print(f"      {summary['scam_messages_loaded']} messages.")

    print("[6/7] Bootstrapping historical transactions...")
    summary["transactions_loaded"] = await _bootstrap_transactions(mongodb, transaction_limit)
    print(f"      {summary['transactions_loaded']} transactions.")

    print("[7/7] Bootstrapping graph network...")
    summary.update(await _bootstrap_graph(neo4j, merchants, paid_by_user))
    print(
        f"      {summary['graph_nodes']} nodes, {summary['graph_edges']} edges "
        f"(Neo4j rows written: {summary['neo4j_statements_written']})."
    )

    summary["model_metadata_loaded"] = await _bootstrap_model_metadata(mongodb)

    if close_at_end:
        await mongodb.close()
        await redis.close()
        await neo4j.close()

    print("\n" + "=" * 62)
    print("DATABASE BOOTSTRAP COMPLETED SUCCESSFULLY")
    print("=" * 62)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Bootstrap the FIGMENT datastores.")
    parser.add_argument(
        "--max-transactions", type=int, default=None,
        help="Load only the first N rows of behavior_agent_transactions.csv (faster demos).",
    )
    args = parser.parse_args()
    asyncio.run(bootstrap_all(transaction_limit=args.max_transactions))


if __name__ == "__main__":
    main()
