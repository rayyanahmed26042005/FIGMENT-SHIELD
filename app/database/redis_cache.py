"""
FIGMENT Database — Redis cache client with in-memory fallback.
Provides millisecond-latency lookup for user history and merchant risk.
"""

import time
from typing import Optional, Dict, Any, List
from app.utils.logger import get_logger

logger = get_logger(__name__)


class InMemoryCache:
    """
    In-memory cache simulating Redis with TTL support.
    Used when Redis is not available.
    """

    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}
        # _store[key] = {"value": ..., "expires_at": timestamp or None}
        self._connected = True
        self._hits = 0
        self._misses = 0
        logger.info("InMemoryCache initialized (no real Redis)")

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def hit_rate(self) -> float:
        total = self._hits + self._misses
        return self._hits / total if total > 0 else 0.0

    async def get(self, key: str) -> Optional[str]:
        """Get a value by key, respecting TTL."""
        entry = self._store.get(key)
        if entry is None:
            self._misses += 1
            return None

        if entry["expires_at"] and time.time() > entry["expires_at"]:
            del self._store[key]
            self._misses += 1
            return None

        self._hits += 1
        return entry["value"]

    async def set(self, key: str, value: str, ttl_seconds: Optional[int] = None):
        """Set a key-value pair with optional TTL."""
        expires_at = time.time() + ttl_seconds if ttl_seconds else None
        self._store[key] = {"value": value, "expires_at": expires_at}

    async def delete(self, key: str) -> bool:
        """Delete a key."""
        if key in self._store:
            del self._store[key]
            return True
        return False

    async def incr(self, key: str) -> int:
        """Increment a counter key."""
        entry = self._store.get(key)
        if entry is None:
            await self.set(key, "1")
            return 1
        val = int(entry["value"]) + 1
        entry["value"] = str(val)
        return val

    async def lpush(self, key: str, value: str):
        """Push to the left of a list."""
        entry = self._store.get(key)
        if entry is None:
            await self.set(key, value)
            self._store[key]["_list"] = [value]
        else:
            if "_list" not in entry:
                entry["_list"] = []
            entry["_list"].insert(0, value)

    async def lrange(self, key: str, start: int, stop: int) -> List[str]:
        """Get a range from a list."""
        entry = self._store.get(key)
        if entry is None or "_list" not in entry:
            return []
        lst = entry["_list"]
        if stop == -1:
            return lst[start:]
        return lst[start:stop + 1]

    async def expire(self, key: str, ttl_seconds: int):
        """Set expiration on existing key."""
        if key in self._store:
            self._store[key]["expires_at"] = time.time() + ttl_seconds

    async def close(self):
        self._connected = False


class RedisCache:
    """
    Async Redis client wrapper.
    Falls back to InMemoryCache when Redis is not available.
    """

    def __init__(self, url: str):
        self._url = url
        self._client = None
        self._connected = False
        self._fallback = InMemoryCache()
        # Hit/miss are tracked here rather than delegated to the fallback,
        # otherwise the ratio reported by /metrics describes the in-memory
        # store even when real Redis is serving every read.
        self._hits = 0
        self._misses = 0
        self._errors = 0

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def hit_rate(self) -> float:
        """Fraction of reads served from cache, across whichever backend is live."""
        total = self._hits + self._misses
        return self._hits / total if total > 0 else 0.0

    @property
    def stats(self) -> Dict[str, Any]:
        """Cache counters for the /metrics endpoint."""
        return {
            "backend": "redis" if self._connected else "in-memory",
            "hits": self._hits,
            "misses": self._misses,
            "errors": self._errors,
            "hit_rate": round(self.hit_rate, 4),
        }

    def _record(self, value: Optional[str]) -> Optional[str]:
        if value is None:
            self._misses += 1
        else:
            self._hits += 1
        return value

    async def connect(self) -> bool:
        """Attempt to connect to Redis."""
        try:
            import redis.asyncio as aioredis

            self._client = aioredis.from_url(
                self._url, decode_responses=True, socket_timeout=3
            )
            await self._client.ping()
            self._connected = True
            logger.info(f"Connected to Redis at {self._url}")
            return True
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}. Using in-memory cache.")
            self._connected = False
            return False

    async def get(self, key: str) -> Optional[str]:
        if self._connected and self._client:
            try:
                return self._record(await self._client.get(key))
            except Exception as exc:
                self._errors += 1
                logger.warning("Redis GET %s failed (%s); serving from fallback.", key, exc)
        return self._record(await self._fallback.get(key))

    async def mget(self, keys: List[str]) -> List[Optional[str]]:
        """Fetch several keys in one round trip.

        The transaction hot path reads five baseline keys per request; batching
        them turns five sequential RTTs into one, which matters more than any
        single-key optimisation at the target latency.
        """
        if not keys:
            return []
        if self._connected and self._client:
            try:
                values = await self._client.mget(keys)
                return [self._record(value) for value in values]
            except Exception as exc:
                self._errors += 1
                logger.warning("Redis MGET failed (%s); serving from fallback.", exc)
        return [self._record(await self._fallback.get(key)) for key in keys]

    async def set(self, key: str, value: str, ttl_seconds: Optional[int] = None):
        if self._connected and self._client:
            try:
                if ttl_seconds:
                    await self._client.setex(key, ttl_seconds, value)
                else:
                    await self._client.set(key, value)
                return
            except Exception as exc:
                self._errors += 1
                logger.warning("Redis SET %s failed (%s); writing to fallback.", key, exc)
        await self._fallback.set(key, value, ttl_seconds)

    async def mset(self, items: Dict[str, str], ttl_seconds: Optional[int] = None):
        """Write several keys with the same TTL in one pipeline."""
        if not items:
            return
        if self._connected and self._client:
            try:
                pipeline = self._client.pipeline(transaction=False)
                for key, value in items.items():
                    if ttl_seconds:
                        pipeline.setex(key, ttl_seconds, value)
                    else:
                        pipeline.set(key, value)
                await pipeline.execute()
                return
            except Exception as exc:
                self._errors += 1
                logger.warning("Redis pipelined MSET failed (%s); writing to fallback.", exc)
        for key, value in items.items():
            await self._fallback.set(key, value, ttl_seconds)

    async def delete(self, key: str) -> bool:
        if self._connected and self._client:
            try:
                return bool(await self._client.delete(key))
            except Exception:
                self._errors += 1
        return await self._fallback.delete(key)

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """Increment a counter and (re)arm its TTL in a single round trip.

        Used for the 1h/24h sliding windows, which previously cost an INCR plus
        a separate EXPIRE per window.
        """
        if self._connected and self._client:
            try:
                pipeline = self._client.pipeline(transaction=False)
                pipeline.incr(key)
                pipeline.expire(key, ttl_seconds)
                results = await pipeline.execute()
                return int(results[0])
            except Exception as exc:
                self._errors += 1
                logger.warning("Redis INCR %s failed (%s); using fallback.", key, exc)
        value = await self._fallback.incr(key)
        await self._fallback.expire(key, ttl_seconds)
        return value

    async def incr(self, key: str) -> int:
        if self._connected and self._client:
            try:
                return await self._client.incr(key)
            except Exception:
                self._errors += 1
        return await self._fallback.incr(key)

    async def lpush(self, key: str, value: str):
        if self._connected and self._client:
            try:
                await self._client.lpush(key, value)
                return
            except Exception:
                pass
        await self._fallback.lpush(key, value)

    async def lrange(self, key: str, start: int, stop: int) -> List[str]:
        if self._connected and self._client:
            try:
                return await self._client.lrange(key, start, stop)
            except Exception:
                pass
        return await self._fallback.lrange(key, start, stop)

    async def expire(self, key: str, ttl_seconds: int):
        if self._connected and self._client:
            try:
                await self._client.expire(key, ttl_seconds)
                return
            except Exception:
                pass
        await self._fallback.expire(key, ttl_seconds)

    async def close(self):
        if self._client:
            await self._client.close()
        self._connected = False
