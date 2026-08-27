"""
FIGMENT Database — Repository layer for structured data access.
Provides clean data access methods for Transaction, User, and Merchant entities.
"""

import json
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone

from app.schemas.user import UserProfile
from app.schemas.fraud import FraudLog
from app.utils.logger import get_logger

logger = get_logger(__name__)


class TransactionRepository:
    """CRUD operations for transaction records."""

    def __init__(self, mongodb):
        self._db = mongodb

    async def save_transaction(self, transaction_data: Dict[str, Any]) -> str:
        """Save a raw transaction to the transactions collection."""
        return await self._db.insert_one("transactions", transaction_data)

    async def save_fraud_log(self, fraud_log: FraudLog) -> str:
        """Save a fraud decision log."""
        return await self._db.insert_one("fraud_logs", fraud_log.model_dump())

    async def get_transaction(self, transaction_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a transaction by ID."""
        return await self._db.find_one(
            "fraud_logs", {"transaction_id": transaction_id}
        )

    async def get_user_transactions(
        self, user_id: str, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get recent transactions for a user."""
        return await self._db.find_many(
            "fraud_logs", {"user_id": user_id}, limit=limit
        )

    async def get_transaction_count(self) -> int:
        """Get total transaction count."""
        return await self._db.count("fraud_logs")

    async def save_interaction_event(self, event: Dict[str, Any]) -> str:
        return await self._db.insert_one("interaction_events", event)

    async def save_fraud_report(self, report: Dict[str, Any]) -> str:
        return await self._db.insert_one("fraud_reports", report)

    async def update_receiver_history(
        self,
        receiver_hash: str,
        amount: float,
        timestamp: datetime,
        receiver_name: Optional[str] = None,
    ) -> None:
        """Record a payment against a receiver's durable history.

        The counters are incremented with a single atomic upsert so concurrent
        transactions to the same receiver cannot lose a write. ``average_amount``
        is then derived from the authoritative total/count: concurrent writers
        each recompute it from the same stored counters, so the field converges
        rather than drifting.
        """
        update: Dict[str, Any] = {
            "$inc": {"transaction_count": 1, "total_amount_sent": amount},
            "$set": {"last_transaction_at": timestamp, "trusted_receiver": True},
            "$setOnInsert": {"first_transaction_at": timestamp},
        }
        if receiver_name:
            update["$set"]["receiver_name"] = receiver_name

        await self._db.update_one(
            "receiver_history", {"receiver_hash": receiver_hash}, update, upsert=True
        )

        current = await self._db.find_one("receiver_history", {"receiver_hash": receiver_hash})
        if not current:
            return
        count = int(current.get("transaction_count") or 1)
        total = float(current.get("total_amount_sent") or amount)
        await self._db.update_one(
            "receiver_history",
            {"receiver_hash": receiver_hash},
            {"$set": {
                "total_amount_sent": round(total, 2),
                "average_amount": round(total / max(count, 1), 2),
            }},
        )

    async def get_receiver_history(self, receiver_hash: str) -> Optional[Dict[str, Any]]:
        """Durable receiver record, used when the Redis receiver cache has expired."""
        return await self._db.find_one("receiver_history", {"receiver_hash": receiver_hash})


class ContactRepository:
    """Saved-contact intelligence.

    A receiver being in the payer's address book is a strong legitimacy signal,
    and its absence is a strong scam signal — but it is deliberately kept out of
    the Isolation Forest feature vector (the model's 21-feature contract is
    frozen). It feeds the rule engine and explainability only.
    """

    CACHE_TTL_SECONDS = 30 * 24 * 3600

    def __init__(self, mongodb, cache=None):
        self._db = mongodb
        self._cache = cache

    @staticmethod
    def cache_key(user_id: str) -> str:
        return f"user:{user_id}:contacts"

    async def get_contacts(self, user_id: str) -> Dict[str, Any]:
        """Return ``{receiver_hash: metadata}`` for a user's saved contacts."""
        doc = await self._db.find_one("contact_history", {"user_id": user_id})
        if not doc:
            return {}
        contacts = doc.get("contacts") or {}
        if isinstance(contacts, list):  # tolerate a bare list of hashes
            return {str(item): {} for item in contacts}
        return contacts

    async def save_contacts(self, user_id: str, contacts: Dict[str, Any]) -> None:
        """Replace a user's contact book (used by the bootstrap loader)."""
        await self._db.update_one(
            "contact_history",
            {"user_id": user_id},
            {"$set": {"contacts": contacts, "updated_at": datetime.now(timezone.utc)}},
            upsert=True,
        )

    async def add_contact(
        self, user_id: str, receiver_hash: str, timestamp: Optional[datetime] = None
    ) -> None:
        """Record that a receiver now behaves like a saved contact.

        Called only after an ALLOW, matching the baseline update rules: a
        challenged or blocked payment must never teach the system that its
        counterparty is trusted.
        """
        when = timestamp or datetime.now(timezone.utc)
        contacts = await self.get_contacts(user_id)
        entry = dict(contacts.get(receiver_hash) or {})
        entry["payment_count"] = int(entry.get("payment_count", 0)) + 1
        entry.setdefault("first_seen", when.isoformat())
        entry["last_seen"] = when.isoformat()
        # Derived from payment behaviour rather than a real address-book import.
        entry["source"] = entry.get("source", "INFERRED")
        contacts[receiver_hash] = entry
        await self.save_contacts(user_id, contacts)
        if self._cache is not None:
            await self._cache.set(
                self.cache_key(user_id), json.dumps(contacts), self.CACHE_TTL_SECONDS
            )


class BaselineRepository:
    """Durable mirror of the Redis behavioural baseline.

    Redis holds the live baseline with a TTL; MongoDB holds the authoritative
    copy. When a key expires the cache is rehydrated from here instead of the
    user silently reverting to "brand new user" behaviour, which would make
    every merchant look unknown and every device look new.
    """

    COLLECTION = "user_baselines"
    TRUSTED_FIELDS = (
        "trusted_merchants",
        "trusted_receivers",
        "trusted_devices",
        "trusted_locations",
    )

    def __init__(self, mongodb):
        self._db = mongodb

    async def load(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Return the stored baseline document, or None if never persisted."""
        doc = await self._db.find_one(self.COLLECTION, {"user_id": user_id})
        if doc:
            doc.pop("_id", None)
        return doc

    async def save(
        self,
        user_id: str,
        baseline: Dict[str, Any],
        trusted: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Persist the baseline and trusted-entity maps for a user."""
        payload: Dict[str, Any] = {
            "baseline": baseline,
            "updated_at": datetime.now(timezone.utc),
        }
        for field in self.TRUSTED_FIELDS:
            if trusted and field in trusted:
                payload[field] = trusted[field]
        await self._db.update_one(
            self.COLLECTION, {"user_id": user_id}, {"$set": payload}, upsert=True
        )


class UserRepository:
    """CRUD operations for user profiles."""

    def __init__(self, mongodb):
        self._db = mongodb

    async def get_user(self, user_id: str) -> Optional[UserProfile]:
        """Get user profile by ID."""
        doc = await self._db.find_one("user_profiles", {"user_id": user_id})
        if not doc:  # Backward compatibility with pre-v1.2 collections.
            doc = await self._db.find_one("users", {"user_id": user_id})
        if doc:
            # Remove MongoDB's _id field if present
            doc.pop("_id", None)
            return UserProfile(**doc)
        return None

    async def save_user(self, user: UserProfile) -> str:
        """Insert or update a user profile in one atomic upsert."""
        await self._db.update_one(
            "user_profiles",
            {"user_id": user.user_id},
            {"$set": user.model_dump()},
            upsert=True,
        )
        return user.user_id

    async def update_user_after_transaction(
        self,
        user_id: str,
        city: str,
        device_id: str,
        merchant_name: str,
        receiver_vpa: str,
        amount: float,
        network_type: str,
    ):
        """Update user profile fields after a transaction is processed."""
        user = await self.get_user(user_id)
        if user is None:
            # Create new user profile
            user = UserProfile(
                user_id=user_id,
                home_city=city,
                known_devices=[device_id],
                favorite_merchants=[merchant_name],
                favorite_receivers=[receiver_vpa],
                average_amount=amount,
                total_transactions=1,
                last_city=city,
                last_device=device_id,
                last_network_type=network_type,
            )
            await self.save_user(user)
            return

        # Update existing profile
        update_fields = {
            "last_city": city,
            "last_device": device_id,
            "last_network_type": network_type,
            "total_transactions": user.total_transactions + 1,
        }

        # Update running average
        n = user.total_transactions
        new_avg = (user.average_amount * n + amount) / (n + 1)
        update_fields["average_amount"] = round(new_avg, 2)

        # Add device if new
        if device_id not in user.known_devices:
            devices = user.known_devices + [device_id]
            update_fields["known_devices"] = devices[-10:]  # Keep last 10

        # Add merchant if new
        if merchant_name not in user.favorite_merchants:
            merchants = user.favorite_merchants + [merchant_name]
            update_fields["favorite_merchants"] = merchants[-20:]  # Keep last 20

        # Add receiver if new
        if receiver_vpa not in user.favorite_receivers:
            receivers = user.favorite_receivers + [receiver_vpa]
            update_fields["favorite_receivers"] = receivers[-20:]

        await self._db.update_one(
            "user_profiles", {"user_id": user_id}, {"$set": update_fields}
        )


class MerchantRepository:
    """CRUD operations for merchant profiles."""

    def __init__(self, mongodb):
        self._db = mongodb

    async def get_merchant(self, merchant_id: str) -> Optional[Dict[str, Any]]:
        """Get merchant profile."""
        return await self._db.find_one(
            "merchant_profiles", {"merchant_id": merchant_id}
        )

    async def get_merchant_by_vpa(self, merchant_vpa: str) -> Optional[Dict[str, Any]]:
        """Look up a merchant by the VPA a transaction actually carries."""
        return await self._db.find_one("merchant_profiles", {"vpa": merchant_vpa})

    async def get_merchant_by_name(self, merchant_name: str) -> Optional[Dict[str, Any]]:
        """Fallback lookup by display name.

        Some UPI intents carry a display name whose VPA does not match our
        records (aggregator handles change more often than brand names do), so
        the name is a useful second chance before giving up on the merchant.
        """
        return await self._db.find_one(
            "merchant_profiles", {"merchant_name": merchant_name}
        )

    async def is_blacklisted(self, merchant_vpa: str) -> bool:
        """Check if a merchant VPA is blacklisted."""
        doc = await self._db.find_one(
            "merchant_profiles", {"vpa": merchant_vpa, "blacklisted": True}
        )
        return doc is not None
