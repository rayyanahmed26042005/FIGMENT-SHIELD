"""
FIGMENT Database — MongoDB client with in-memory fallback.
Uses Motor for async MongoDB operations when available,
falls back to an in-memory dict store for development without Docker.
"""

from typing import Optional, Dict, List, Any
from app.utils.logger import get_logger

logger = get_logger(__name__)


class InMemoryMongoDB:
    """
    In-memory MongoDB simulation using Python dicts.
    Provides the same interface as the real MongoDB client
    so the rest of the application doesn't need to know the difference.
    """

    # Collections the application expects to exist. Pre-declaring them keeps
    # `count()` returning 0 rather than KeyError-ing on a fresh process, and
    # documents the v1.2 storage contract in one place.
    KNOWN_COLLECTIONS = (
        "users",                # pre-v1.2 profile collection, still read for compatibility
        "user_profiles",
        "user_baselines",       # durable copy of the Redis behavioural baseline
        "transactions",
        "merchant_profiles",
        "receiver_history",
        "contact_history",
        "interaction_events",
        "fraud_logs",
        "fraud_reports",
        "model_metadata",
        "agent_scores",
    )

    def __init__(self):
        self._collections: Dict[str, List[Dict[str, Any]]] = {
            name: [] for name in self.KNOWN_COLLECTIONS
        }
        self._connected = True
        logger.info("InMemoryMongoDB initialized (no real MongoDB)")

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def insert_one(self, collection: str, document: Dict[str, Any]) -> str:
        """Insert a single document."""
        if collection not in self._collections:
            self._collections[collection] = []
        self._collections[collection].append(document)
        return document.get("_id", str(len(self._collections[collection])))

    async def insert_many(self, collection: str, documents: List[Dict[str, Any]]) -> int:
        """Insert a batch of documents, returning how many were stored."""
        if collection not in self._collections:
            self._collections[collection] = []
        self._collections[collection].extend(documents)
        return len(documents)

    async def find_one(
        self, collection: str, query: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Find a single document matching the query."""
        for doc in self._collections.get(collection, []):
            if all(doc.get(k) == v for k, v in query.items()):
                return doc
        return None

    async def find_many(
        self, collection: str, query: Dict[str, Any], limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Find multiple documents matching the query."""
        results = []
        for doc in self._collections.get(collection, []):
            if all(doc.get(k) == v for k, v in query.items()):
                results.append(doc)
                if len(results) >= limit:
                    break
        return results

    async def update_one(
        self,
        collection: str,
        query: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
    ) -> bool:
        """Update a single document, optionally inserting it when absent.

        Supports the ``$set``, ``$inc`` and ``$setOnInsert`` operators the
        application actually uses; a bare document is treated as ``$set`` for
        backward compatibility with older call sites.
        """
        for doc in self._collections.get(collection, []):
            if all(doc.get(k) == v for k, v in query.items()):
                self._apply_update(doc, update, inserted=False)
                return True

        if not upsert:
            return False

        document: Dict[str, Any] = dict(query)
        self._apply_update(document, update, inserted=True)
        await self.insert_one(collection, document)
        return True

    @staticmethod
    def _apply_update(doc: Dict[str, Any], update: Dict[str, Any], inserted: bool) -> None:
        """Apply Mongo-style update operators to an in-memory document."""
        operators = {k: v for k, v in update.items() if k.startswith("$")}
        if not operators:  # Legacy call style: the whole dict is a $set payload.
            doc.update(update)
            return

        for key, value in operators.get("$set", {}).items():
            doc[key] = value
        for key, amount in operators.get("$inc", {}).items():
            doc[key] = (doc.get(key) or 0) + amount
        for key, value in operators.get("$min", {}).items():
            current = doc.get(key)
            if current is None or value < current:
                doc[key] = value
        for key, value in operators.get("$max", {}).items():
            current = doc.get(key)
            if current is None or value > current:
                doc[key] = value
        if inserted:
            for key, value in operators.get("$setOnInsert", {}).items():
                doc.setdefault(key, value)

    async def delete_many(self, collection: str, query: Dict[str, Any]) -> int:
        """Delete every document matching the query, returning the count."""
        existing = self._collections.get(collection, [])
        if not query:
            self._collections[collection] = []
            return len(existing)
        kept = [d for d in existing if not all(d.get(k) == v for k, v in query.items())]
        removed = len(existing) - len(kept)
        self._collections[collection] = kept
        return removed

    async def create_index(self, collection: str, keys, unique: bool = False) -> bool:
        """No-op: the in-memory store scans linearly and needs no indexes."""
        if collection not in self._collections:
            self._collections[collection] = []
        return True

    async def count(self, collection: str, query: Optional[Dict[str, Any]] = None) -> int:
        """Count documents in a collection."""
        if query is None:
            return len(self._collections.get(collection, []))
        return len(await self.find_many(collection, query, limit=999999))

    async def aggregate(
        self, collection: str, pipeline: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Basic aggregation (simplified — returns all documents)."""
        return self._collections.get(collection, [])

    async def close(self):
        """Close the connection (no-op for in-memory)."""
        self._connected = False

    def seed_collection(self, collection: str, documents: List[Dict[str, Any]]):
        """Seed a collection with initial data (for sample data loading)."""
        if collection not in self._collections:
            self._collections[collection] = []
        self._collections[collection].extend(documents)
        logger.info(f"Seeded {collection} with {len(documents)} documents")


class MongoDBClient:
    """
    Async MongoDB client using Motor.
    Falls back to InMemoryMongoDB if connection fails.
    """

    def __init__(self, uri: str, db_name: str):
        self._uri = uri
        self._db_name = db_name
        self._client = None
        self._db = None
        self._connected = False
        self._fallback = InMemoryMongoDB()

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def connect(self) -> bool:
        """Attempt to connect to MongoDB."""
        try:
            from motor.motor_asyncio import AsyncIOMotorClient

            self._client = AsyncIOMotorClient(self._uri, serverSelectionTimeoutMS=3000)
            # Test connection
            await self._client.admin.command("ping")
            self._db = self._client[self._db_name]
            self._connected = True
            logger.info(f"Connected to MongoDB at {self._uri}")
            return True
        except Exception as e:
            logger.warning(f"MongoDB connection failed: {e}. Using in-memory fallback.")
            self._connected = False
            return False

    async def insert_one(self, collection: str, document: Dict[str, Any]) -> str:
        if self._connected and self._db is not None:
            result = await self._db[collection].insert_one(document)
            return str(result.inserted_id)
        return await self._fallback.insert_one(collection, document)

    async def insert_many(self, collection: str, documents: List[Dict[str, Any]]) -> int:
        """Bulk insert. Used by the bootstrap loader for the large CSV datasets."""
        if not documents:
            return 0
        if self._connected and self._db is not None:
            result = await self._db[collection].insert_many(documents, ordered=False)
            return len(result.inserted_ids)
        return await self._fallback.insert_many(collection, documents)

    async def find_one(
        self, collection: str, query: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        if self._connected and self._db is not None:
            return await self._db[collection].find_one(query)
        return await self._fallback.find_one(collection, query)

    async def find_many(
        self, collection: str, query: Dict[str, Any], limit: int = 100
    ) -> List[Dict[str, Any]]:
        if self._connected and self._db is not None:
            cursor = self._db[collection].find(query).limit(limit)
            return await cursor.to_list(length=limit)
        return await self._fallback.find_many(collection, query, limit)

    async def update_one(
        self,
        collection: str,
        query: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
    ) -> bool:
        if self._connected and self._db is not None:
            result = await self._db[collection].update_one(query, update, upsert=upsert)
            # An upsert that inserts reports modified_count == 0, so treat a new
            # ``upserted_id`` as success too.
            return bool(result.modified_count) or result.upserted_id is not None
        return await self._fallback.update_one(collection, query, update, upsert=upsert)

    async def delete_many(self, collection: str, query: Dict[str, Any]) -> int:
        """Delete matching documents. Used by ``bootstrap --reset``."""
        if self._connected and self._db is not None:
            result = await self._db[collection].delete_many(query)
            return int(result.deleted_count)
        return await self._fallback.delete_many(collection, query)

    async def create_index(self, collection: str, keys, unique: bool = False) -> bool:
        """Create an index, tolerating an existing conflicting definition."""
        if self._connected and self._db is not None:
            try:
                await self._db[collection].create_index(keys, unique=unique)
                return True
            except Exception as exc:
                logger.warning(f"Could not create index on {collection}.{keys}: {exc}")
                return False
        return await self._fallback.create_index(collection, keys, unique=unique)

    async def count(self, collection: str, query: Optional[Dict[str, Any]] = None) -> int:
        if self._connected and self._db is not None:
            if query:
                return await self._db[collection].count_documents(query)
            return await self._db[collection].estimated_document_count()
        return await self._fallback.count(collection, query)

    async def close(self):
        if self._client:
            self._client.close()
        self._connected = False

    def seed_collection(self, collection: str, documents: List[Dict[str, Any]]):
        """Seed the fallback store with initial data."""
        self._fallback.seed_collection(collection, documents)
