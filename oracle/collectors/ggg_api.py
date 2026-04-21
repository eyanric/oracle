"""
GGG Public Ladder and Character API client for ORACLE.

Endpoints used (no auth required):
  GET https://api.pathofexile.com/ladders/{league}?limit=N&offset=N
    → Returns up to 200 entries per call (max 15000 total tracked)

Endpoints that require OAuth2:
  GET https://api.pathofexile.com/character/{name}
  GET https://api.pathofexile.com/character/{name}/items
  POST https://api.pathofexile.com/character/{name}/passives

If ggg_client_id / ggg_client_secret are set in config, this client obtains
a client_credentials token and uses it to fetch extra character data.

Rate limit: GGG allows ~45 requests per minute on the public endpoints.
We use 1.5 seconds between requests to stay well below that.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

import httpx

from oracle.config import OracleConfig
from oracle.db.cache import Cache, url_key
from oracle.models.build import BuildEntry
from oracle.models.item import Item, ItemMod, ItemSlot, ItemSocket
from oracle.models.passive import PassiveTree
from oracle.models.skill import SkillGem, SkillLink, SkillSetup

log = logging.getLogger(__name__)

_LADDER_BASE = "https://api.pathofexile.com/ladders"
_CHAR_BASE = "https://api.pathofexile.com/character"
_TOKEN_URL = "https://www.pathofexile.com/oauth/token"
_LADDER_MAX_PAGE = 200      # GGG returns max 200 per call
_REQUEST_DELAY = 1.5        # seconds between GGG API requests
_MAX_TOTAL = 15_000         # GGG publicly tracks up to 15k characters per league
_USER_AGENT = "ORACLE/0.1 (build analysis tool)"


class GGGApiClient:
    def __init__(self, config: OracleConfig, cache: Cache) -> None:
        self._config = config
        self._cache = cache
        self._token: Optional[str] = None
        self._token_expiry: float = 0.0
        self._last_request: float = 0.0

    # ── Public API ────────────────────────────────────────────────────────────

    async def fetch_ladder(self, max_entries: int = 200) -> list[BuildEntry]:
        """
        Fetch ladder entries from the public GGG API.
        Filters by class are applied client-side since the API doesn't support them.
        """
        league = self._config.league
        class_filter = self._config.filters.class_name.lower()
        min_level = self._config.filters.min_level

        cache_key = url_key(f"ggg_ladder_{league}_{max_entries}")
        cached = await self._cache.get_json(cache_key)
        if cached is not None:
            log.info("GGG ladder: cache hit (%d entries)", len(cached))
            return [BuildEntry(**e) for e in cached]

        entries: list[BuildEntry] = []
        total_needed = min(max_entries * 5, _MAX_TOTAL)  # overfetch to support class filter
        offset = 0

        async with httpx.AsyncClient(headers={"User-Agent": _USER_AGENT}, timeout=30) as client:
            while offset < total_needed:
                page_size = min(_LADDER_MAX_PAGE, total_needed - offset)
                url = f"{_LADDER_BASE}/{league}?limit={page_size}&offset={offset}"
                data = await self._get_json(client, url)
                if not data or "entries" not in data:
                    log.warning("GGG ladder: no entries in response at offset %d", offset)
                    break

                page_entries = data["entries"]
                if not page_entries:
                    break

                for raw in page_entries:
                    char = raw.get("character", {})
                    acct = raw.get("account", {})
                    char_class = char.get("class", "")
                    level = char.get("level", 0)

                    if class_filter and char_class.lower() != class_filter:
                        continue
                    if level < min_level:
                        continue

                    entry = BuildEntry(
                        character_name=char.get("name", ""),
                        account_name=acct.get("name", ""),
                        character_class=char_class,
                        level=level,
                        rank=raw.get("rank", 0),
                        league=league,
                        experience=char.get("experience", 0),
                        twitch=acct.get("twitch", {}).get("name", ""),
                    )
                    entries.append(entry)

                    if len(entries) >= max_entries:
                        break

                if len(entries) >= max_entries:
                    break

                total_in_league = data.get("total", 0)
                offset += page_size
                if offset >= total_in_league:
                    break

        log.info("GGG ladder: fetched %d matching entries", len(entries))
        await self._cache.set_json(
            cache_key,
            [self._entry_to_dict(e) for e in entries],
            ttl=self._config.cache_ttl,
        )
        return entries

    async def fetch_character_items(self, entry: BuildEntry) -> list[Item]:
        """
        Fetch equipped items for a character via OAuth2.
        Requires ggg_client_id and ggg_client_secret to be set.
        Returns empty list if auth is not configured.
        """
        if not self._config.ggg_client_id:
            return []

        token = await self._ensure_token()
        cache_key = url_key(f"ggg_items_{entry.character_name}")
        cached = await self._cache.get_json(cache_key)
        if cached is not None:
            return [self._parse_item(it) for it in cached]

        url = f"{_CHAR_BASE}/{entry.character_name}/items"
        async with httpx.AsyncClient(
            headers={"User-Agent": _USER_AGENT, "Authorization": f"Bearer {token}"},
            timeout=30,
        ) as client:
            data = await self._get_json(client, url)

        if not data:
            return []

        raw_items = data.get("items", [])
        await self._cache.set_json(cache_key, raw_items, ttl=self._config.cache_ttl)
        return [self._parse_item(it) for it in raw_items]

    async def fetch_character_passives(self, entry: BuildEntry) -> Optional[PassiveTree]:
        """
        Fetch allocated passive nodes via OAuth2.
        Returns None if auth is not configured.
        """
        if not self._config.ggg_client_id:
            return None

        token = await self._ensure_token()
        cache_key = url_key(f"ggg_passives_{entry.character_name}")
        cached = await self._cache.get_json(cache_key)
        if cached is not None:
            return self._parse_passives(cached)

        url = f"{_CHAR_BASE}/{entry.character_name}/passives"
        async with httpx.AsyncClient(
            headers={"User-Agent": _USER_AGENT, "Authorization": f"Bearer {token}"},
            timeout=30,
        ) as client:
            async with client.stream("POST", url) as resp:
                resp.raise_for_status()
                data = resp.json()

        await self._cache.set_json(cache_key, data, ttl=self._config.cache_ttl)
        return self._parse_passives(data)

    # ── OAuth2 ────────────────────────────────────────────────────────────────

    async def _ensure_token(self) -> str:
        if self._token and time.time() < self._token_expiry - 60:
            return self._token

        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                _TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._config.ggg_client_id,
                    "client_secret": self._config.ggg_client_secret,
                    "scope": "account:characters account:items",
                },
            )
            resp.raise_for_status()
            body = resp.json()

        self._token = body["access_token"]
        self._token_expiry = time.time() + body.get("expires_in", 3600)
        return self._token  # type: ignore[return-value]

    # ── HTTP helper ───────────────────────────────────────────────────────────

    async def _get_json(self, client: httpx.AsyncClient, url: str) -> dict | None:
        """Rate-limited GET with basic error handling."""
        elapsed = time.time() - self._last_request
        if elapsed < _REQUEST_DELAY:
            await asyncio.sleep(_REQUEST_DELAY - elapsed)

        try:
            resp = await client.get(url)
            self._last_request = time.time()
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            log.warning("GGG API HTTP error: %s %s", exc.response.status_code, url)
            return None
        except Exception as exc:
            log.warning("GGG API request failed: %s — %s", url, exc)
            return None

    # ── Parsers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _parse_item(raw: dict) -> Item:
        """Convert a raw GGG item JSON object into an Item model."""
        # Map GGG inventoryId to our ItemSlot
        slot_map: dict[str, ItemSlot] = {
            "Helm": ItemSlot.HELM,
            "BodyArmour": ItemSlot.BODY,
            "Gloves": ItemSlot.GLOVES,
            "Boots": ItemSlot.BOOTS,
            "Weapon": ItemSlot.WEAPON,
            "Offhand": ItemSlot.OFFHAND,
            "Ring": ItemSlot.RING1,
            "Ring2": ItemSlot.RING2,
            "Amulet": ItemSlot.AMULET,
            "Belt": ItemSlot.BELT,
            "Flask1": ItemSlot.FLASK1,
            "Flask2": ItemSlot.FLASK2,
            "Flask3": ItemSlot.FLASK3,
            "Flask4": ItemSlot.FLASK4,
            "Flask5": ItemSlot.FLASK5,
        }
        inventory_id = raw.get("inventoryId", "")
        slot = slot_map.get(inventory_id, ItemSlot.HELM)

        links = 0
        sockets: list[ItemSocket] = []
        for s in raw.get("sockets", []):
            sockets.append(ItemSocket(group=s.get("group", 0), colour=s.get("sColour", "W")))
        if sockets:
            # Count largest socket group
            from collections import Counter
            groups = Counter(s.group for s in sockets)
            links = max(groups.values())

        def parse_mods(raw_mods: list[dict], mod_type: str) -> list[ItemMod]:
            result = []
            for m in (raw_mods or []):
                text = m if isinstance(m, str) else m.get("line", m.get("text", ""))
                result.append(ItemMod(text=text, mod_type=mod_type))
            return result

        name = raw.get("name", "")
        base_type = raw.get("typeLine", raw.get("baseType", ""))
        # GGG sometimes sets name == typeLine for magic/normal items
        if name == base_type:
            name = base_type

        rarity_map = {0: "Normal", 1: "Magic", 2: "Rare", 3: "Unique"}
        rarity = rarity_map.get(raw.get("frameType", 0), "Normal")

        return Item(
            name=name,
            base_type=base_type,
            rarity=rarity,
            slot=slot,
            item_level=raw.get("ilvl", 0),
            quality=int(str(raw.get("quality", "0")).replace("%", "").strip() or 0),
            links=links,
            sockets=sockets,
            implicit_mods=parse_mods(raw.get("implicitMods", []), "implicit"),
            explicit_mods=parse_mods(raw.get("explicitMods", []), "explicit"),
            crafted_mods=parse_mods(raw.get("craftedMods", []), "crafted"),
            enchant_mods=parse_mods(raw.get("enchantMods", []), "enchant"),
            fractured_mods=parse_mods(raw.get("fracturedMods", []), "fractured"),
            corrupted=raw.get("corrupted", False),
        )

    @staticmethod
    def _parse_passives(data: dict) -> PassiveTree:
        hashes = data.get("hashes", [])
        return PassiveTree(
            version=str(data.get("passivesVersion", "")),
            class_id=data.get("character", {}).get("classId", 0),
            ascendancy_id=data.get("character", {}).get("ascendancyClass", 0),
            allocated_nodes=hashes,
        )

    @staticmethod
    def _entry_to_dict(e: BuildEntry) -> dict:
        return {
            "character_name": e.character_name,
            "account_name": e.account_name,
            "character_class": e.character_class,
            "level": e.level,
            "rank": e.rank,
            "league": e.league,
            "experience": e.experience,
            "pob_code": e.pob_code,
            "pob_url": e.pob_url,
            "twitch": e.twitch,
            "ninja_url": e.ninja_url,
        }
