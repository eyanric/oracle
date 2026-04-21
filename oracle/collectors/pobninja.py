"""
PoB code fetcher for ORACLE.

Handles:
  1. pobb.in links  → GET https://pobb.in/{code}/raw → plaintext PoB code
  2. pastebin.com   → GET https://pastebin.com/raw/{id} → plaintext PoB code
  3. poe.build      → GET https://poe.build/build/{id}/raw → plaintext PoB code

All PoB codes are base64url-encoded, zlib-deflated XML strings conforming to
the Path of Building build format.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Optional

import httpx

from oracle.config import OracleConfig
from oracle.db.cache import Cache, url_key
from oracle.models.build import BuildEntry

log = logging.getLogger(__name__)

_REQUEST_DELAY = 1.0        # seconds between external requests
_USER_AGENT = "ORACLE/0.1 (build analysis tool)"

# Patterns to extract PoB code from raw URLs
_POBB_IN_PATTERN = re.compile(r"pobb\.in/([a-zA-Z0-9_-]+)")
_PASTEBIN_PATTERN = re.compile(r"pastebin\.com/(?:raw/)?([a-zA-Z0-9]+)")
_POE_BUILD_PATTERN = re.compile(r"poe\.build/build/([a-zA-Z0-9_-]+)")

# poe.ninja also embeds a "pob" query parameter on character pages sometimes
_POB_PARAM_PATTERN = re.compile(r"[?&]pob=([a-zA-Z0-9+/=_-]+)")


class PoBFetcher:
    """Downloads raw PoB code strings from pobb.in, pastebin, and poe.build."""

    def __init__(self, config: OracleConfig, cache: Cache) -> None:
        self._config = config
        self._cache = cache
        self._last_request: float = 0.0

    async def fetch_pob_code(self, entry: BuildEntry) -> str:
        """
        Resolve the PoB code for a BuildEntry.
        Returns the raw base64 PoB string or empty string if unavailable.
        """
        # Already have a code
        if entry.pob_code:
            return entry.pob_code

        url = entry.pob_url
        if not url:
            return ""

        cache_key = url_key(f"pob_{url}")
        cached = await self._cache.get(cache_key)
        if cached is not None:
            return cached

        # Some links embed the PoB code directly as ?pob=...
        direct_code = self._extract_pob_param(url)
        if direct_code:
            await self._cache.set(cache_key, direct_code, ttl=self._config.cache_ttl * 24)
            return direct_code

        raw_url = self._resolve_raw_url(url)
        if not raw_url:
            log.debug("Could not resolve raw URL from: %s", url)
            return ""

        code = await self._fetch_raw(raw_url)
        await self._cache.set(cache_key, code, ttl=self._config.cache_ttl * 24)
        return code

    async def fetch_many(
        self,
        entries: list[BuildEntry],
        concurrency: int = 5,
    ) -> dict[str, str]:
        """
        Concurrently fetch PoB codes for multiple entries.
        Returns dict mapping character_name → pob_code.
        """
        semaphore = asyncio.Semaphore(concurrency)

        async def _fetch_one(entry: BuildEntry) -> tuple[str, str]:
            async with semaphore:
                code = await self.fetch_pob_code(entry)
                return entry.character_name, code

        results = await asyncio.gather(*[_fetch_one(e) for e in entries])
        return {name: code for name, code in results if code}

    # ── Internals ─────────────────────────────────────────────────────────────

    def _resolve_raw_url(self, url: str) -> Optional[str]:
        """Convert a share URL to its raw PoB code endpoint."""
        m = _POBB_IN_PATTERN.search(url)
        if m:
            return f"https://pobb.in/{m.group(1)}/raw"

        m = _PASTEBIN_PATTERN.search(url)
        if m:
            return f"https://pastebin.com/raw/{m.group(1)}"

        m = _POE_BUILD_PATTERN.search(url)
        if m:
            return f"https://poe.build/build/{m.group(1)}/raw"

        # Some poe.ninja URLs embed the code directly as a query param
        m = _POB_PARAM_PATTERN.search(url)
        if m:
            return None

        return None

    @staticmethod
    def _extract_pob_param(url: str) -> str:
        m = _POB_PARAM_PATTERN.search(url)
        return m.group(1) if m else ""

    async def _fetch_raw(self, raw_url: str) -> str:
        elapsed = time.time() - self._last_request
        if elapsed < _REQUEST_DELAY:
            await asyncio.sleep(_REQUEST_DELAY - elapsed)

        async with httpx.AsyncClient(
            headers={"User-Agent": _USER_AGENT},
            follow_redirects=True,
            timeout=20,
        ) as client:
            try:
                resp = await client.get(raw_url)
                self._last_request = time.time()
                resp.raise_for_status()
                return resp.text.strip()
            except httpx.HTTPStatusError as exc:
                log.warning("PoB fetch HTTP error %d: %s", exc.response.status_code, raw_url)
                return ""
            except Exception as exc:
                log.warning("PoB fetch failed: %s — %s", raw_url, exc)
                return ""
