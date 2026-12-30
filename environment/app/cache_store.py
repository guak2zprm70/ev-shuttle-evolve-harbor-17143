"""Redis backed dispatch cache with a local memory mode for unit runs.

When REDIS_HOST is present in the environment every operation goes to a
real Redis server through the redis-py client over TCP. The memory mode
exists only for offline unit runs where no cache host is configured, and
it implements the same small command surface the dispatch path uses:
ping, setex, get, delete, sadd, smembers and ttl.
"""

import json
import os
import time

try:
    import redis
except ImportError:  # pragma: no cover - exercised only without the driver
    redis = None

RECEIPT_KEY_PREFIX = "shuttle:receipt:"
BOOKED_SET_KEY = "shuttle:booked"
DEFAULT_TTL_SECONDS = 3600


def redis_settings(environ=None) -> dict:
    values = dict(os.environ if environ is None else environ)
    return {
        "host": values.get("REDIS_HOST", ""),
        "port": int(values.get("REDIS_PORT", "6379")),
        "db": int(values.get("REDIS_DB", "0")),
    }


class RedisCache:
    """One cache handle. Callers close it in a finally block."""

    def __init__(self, host=None, port=6379, db=0, memory=False):
        self._memory = bool(memory or not host)
        self._store: dict[str, tuple[str, float | None]] = {}
        self._sets: dict[str, set[str]] = {}
        self._client = None
        if not self._memory:
            if redis is None:
                raise RuntimeError("redis driver is required when REDIS_HOST is set")
            self._client = redis.Redis(
                host=host,
                port=int(port),
                db=int(db),
                decode_responses=True,
                socket_connect_timeout=5.0,
                socket_timeout=5.0,
            )

    @classmethod
    def from_env(cls, environ=None) -> "RedisCache":
        settings = redis_settings(environ)
        if not settings["host"]:
            return cls(memory=True)
        return cls(host=settings["host"], port=settings["port"], db=settings["db"])

    @property
    def live(self) -> bool:
        return self._client is not None

    def ping(self) -> bool:
        if self._client is not None:
            return bool(self._client.ping())
        return True

    def setex(self, key: str, ttl_seconds: int, value: str) -> bool:
        if self._client is not None:
            return bool(self._client.setex(key, int(ttl_seconds), value))
        self._store[key] = (str(value), time.time() + int(ttl_seconds))
        return True

    def get(self, key: str):
        if self._client is not None:
            return self._client.get(key)
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at is not None and expires_at <= time.time():
            del self._store[key]
            return None
        return value

    def delete(self, *keys: str) -> int:
        if self._client is not None:
            return int(self._client.delete(*keys))
        removed = 0
        for key in keys:
            if self._store.pop(key, None) is not None:
                removed += 1
            if self._sets.pop(key, None) is not None:
                removed += 1
        return removed

    def sadd(self, key: str, *members: str) -> int:
        if self._client is not None:
            return int(self._client.sadd(key, *members))
        bucket = self._sets.setdefault(key, set())
        before = len(bucket)
        bucket.update(str(member) for member in members)
        return len(bucket) - before

    def smembers(self, key: str) -> set:
        if self._client is not None:
            return set(self._client.smembers(key))
        return set(self._sets.get(key, set()))

    def ttl(self, key: str) -> int:
        if self._client is not None:
            return int(self._client.ttl(key))
        entry = self._store.get(key)
        if entry is None or entry[1] is None:
            return -2 if entry is None else -1
        return max(0, int(entry[1] - time.time()))

    def info_stats(self) -> dict:
        if self._client is not None:
            return dict(self._client.info("stats"))
        return {"total_commands_processed": 0, "mode": "memory"}

    def cache_receipt(self, result: dict, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str:
        key = RECEIPT_KEY_PREFIX + str(result["receipt_id"])
        self.setex(key, ttl_seconds, json.dumps(result, sort_keys=True))
        self.sadd(BOOKED_SET_KEY, str(result["shuttle_id"]))
        return key

    def cached_receipt(self, receipt_id: str):
        raw = self.get(RECEIPT_KEY_PREFIX + str(receipt_id))
        return None if raw is None else json.loads(raw)

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            finally:
                self._client = None

    def __enter__(self) -> "RedisCache":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def cache_health(environ=None) -> dict:
    settings = redis_settings(environ)
    if not settings["host"]:
        return {"ok": True, "live": False, "detail": "memory mode, REDIS_HOST unset"}
    cache = RedisCache.from_env(environ)
    try:
        return {
            "ok": cache.ping(),
            "live": True,
            "detail": f"{settings['host']}:{settings['port']}",
        }
    finally:
        cache.close()


def cache_dispatch(result: dict, environ=None) -> dict:
    settings = redis_settings(environ)
    if not settings["host"]:
        return {"cached": False, "live": False}
    cache = RedisCache.from_env(environ)
    try:
        key = cache.cache_receipt(result)
        return {"cached": True, "live": True, "key": key, "ttl": cache.ttl(key)}
    finally:
        cache.close()


def receipt_key(receipt_id: str) -> str:
    return RECEIPT_KEY_PREFIX + str(receipt_id)


def shuttle_key(shuttle_id: str) -> str:
    return "shuttle:state:" + str(shuttle_id)


def cache_summary(environ=None) -> dict:
    settings = redis_settings(environ)
    if not settings["host"]:
        return {"mode": "memory", "live": False, "booked": 0}
    cache = RedisCache.from_env(environ)
    try:
        stats = cache.info_stats()
        return {
            "mode": "redis",
            "live": True,
            "host": settings["host"],
            "port": settings["port"],
            "booked": len(cache.smembers(BOOKED_SET_KEY)),
            "commands_processed": int(stats.get("total_commands_processed", 0)),
            "keyspace_hits": int(stats.get("keyspace_hits", 0)),
            "keyspace_misses": int(stats.get("keyspace_misses", 0)),
        }
    finally:
        cache.close()


KEYSPACE_CATALOG = {
    "shuttle:receipt:": "cached receipt payload by receipt identifier",
    "shuttle:booked": "set of shuttle identifiers currently booked",
    "shuttle:state:": "last known shuttle snapshot by identifier",
    "shuttle:live-probe:": "short lived probe key written by live checks",
    "shuttle:health": "last cache health outcome for depot boards",
    "shuttle:fleet:available": "count of free shuttles at last dispatch",
    "shuttle:fleet:ada": "count of free accessible vans at last dispatch",
    "shuttle:zone:surge": "surge polygon version marker for operators",
    "shuttle:zone:restricted": "restricted polygon version marker",
    "shuttle:charger:": "charger site occupancy by depot node",
    "shuttle:metrics:dispatches": "dispatch counter mirror for dashboards",
    "shuttle:metrics:rejections": "rejection counter mirror by error code",
}


def keyspace_catalog() -> dict:
    return dict(sorted(KEYSPACE_CATALOG.items()))
