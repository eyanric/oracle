"""
SQLite-backed cache for ORACLE.

Caches HTTP responses (raw bytes/text) keyed by URL, with a configurable TTL.
Uses aiosqlite for async access.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

import aiosqlite

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    key       TEXT PRIMARY KEY,
    data      TEXT NOT NULL,
    fetched   INTEGER NOT NULL,
    ttl       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cache_fetched ON cache (fetched);
"""


class Cache:
    def __init__(self, db_path: Path, default_ttl: int = 3600) -> None:
        self._path = db_path
        self._default_ttl = default_ttl
        self._db: aiosqlite.Connection | None = None

    async def open(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._path)
        await self._db.executescript(_SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    async def __aenter__(self) -> "Cache":
        await self.open()
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.close()

    # ── Public API ────────────────────────────────────────────────────────────

    async def get(self, key: str) -> str | None:
        """Return cached value or None if missing/expired."""
        assert self._db
        now = int(time.time())
        async with self._db.execute(
            "SELECT data, fetched, ttl FROM cache WHERE key = ?", (key,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        data, fetched, ttl = row
        if now - fetched > ttl:
            log.debug("Cache expired for key %s", key[:60])
            return None
        return data

    async def set(self, key: str, data: str, ttl: int | None = None) -> None:
        """Store a value with TTL (defaults to instance default)."""
        assert self._db
        effective_ttl = ttl if ttl is not None else self._default_ttl
        now = int(time.time())
        await self._db.execute(
            "INSERT OR REPLACE INTO cache (key, data, fetched, ttl) VALUES (?, ?, ?, ?)",
            (key, data, now, effective_ttl),
        )
        await self._db.commit()

    async def get_json(self, key: str) -> dict | list | None:
        raw = await self.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    async def set_json(self, key: str, data: dict | list, ttl: int | None = None) -> None:
        await self.set(key, json.dumps(data), ttl)

    async def connect(self) -> None:
        """Alias for open() — preferred in __main__.py contexts."""
        await self.open()

    async def purge_expired(self, force: bool = False) -> int:
        """Delete expired entries; returns number of rows removed.
        If force=True, delete ALL entries regardless of TTL.
        """
        assert self._db
        now = int(time.time())
        if force:
            cur = await self._db.execute("DELETE FROM cache")
        else:
            cur = await self._db.execute(
                "DELETE FROM cache WHERE (? - fetched) > ttl", (now,)
            )
        await self._db.commit()
        return cur.rowcount

    async def info(self) -> dict:
        """Return cache stats: count, expired row count, and db file size."""
        assert self._db
        now = int(time.time())
        async with self._db.execute("SELECT COUNT(*) FROM cache") as cur:
            (total,) = await cur.fetchone()  # type: ignore[misc]
        async with self._db.execute(
            "SELECT COUNT(*) FROM cache WHERE (? - fetched) > ttl", (now,)
        ) as cur:
            (expired,) = await cur.fetchone()  # type: ignore[misc]
        size_mb = self._path.stat().st_size / (1024 * 1024) if self._path.exists() else 0.0
        return {"count": total, "expired": expired, "size_mb": size_mb}


def url_key(url: str) -> str:
    """Deterministic cache key derived from a URL."""
    return hashlib.sha256(url.encode()).hexdigest()
