"""
poe.ninja economy API client for ORACLE.

Fetches item prices (chaos-orb value) for the current league to populate
EconomyStats on each build and derive build cost comparisons.

Endpoint:
  GET https://poe.ninja/api/data/itemoverview
      ?league={league}&type={type}&language=en

Types fetched: UniqueWeapon, UniqueArmour, UniqueAccessory, UniqueFlask,
               UniqueJewel, SkillGem

Results are cached per league for 1 hour.
"""
from __future__ import annotations

import logging
from typing import Optional

import httpx

from oracle.db.cache import Cache, url_key
from oracle.models.item import Item, ItemSlot
from oracle.models.metrics import EconomyStats

log = logging.getLogger(__name__)

_BASE_URL = "https://poe.ninja/api/data/itemoverview"
_ITEM_TYPES = [
    "UniqueWeapon",
    "UniqueArmour",
    "UniqueAccessory",
    "UniqueFlask",
    "UniqueJewel",
    "SkillGem",
]
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
# Non-unique slot value approximations (chaos) by item level tier
_RARE_VALUE_BY_ILVL: list[tuple[int, float]] = [
    (86, 15.0),
    (83, 8.0),
    (75, 4.0),
    (0, 1.0),
]


class PoeNinjaEconomy:
    """Fetches item prices from poe.ninja and values builds."""

    async def fetch_prices(self, league: str, cache: Cache) -> dict[str, float]:
        """
        Download prices for all tracked item types in *league*.
        Returns a mapping of item_name → chaos_value (best match by name).
        Cached for 1 hour.
        """
        cache_key = url_key(f"poeninja_prices_{league}_v2")
        cached = await cache.get_json(cache_key)
        if cached is not None:
            log.info("Economy prices: cache hit (%d items)", len(cached))
            return cached

        prices: dict[str, float] = {}
        async with httpx.AsyncClient(
            headers={"User-Agent": _USER_AGENT},
            timeout=20,
            follow_redirects=True,
        ) as client:
            for item_type in _ITEM_TYPES:
                try:
                    resp = await client.get(
                        _BASE_URL,
                        params={"league": league, "type": item_type, "language": "en"},
                    )
                    if resp.status_code != 200:
                        log.debug("poe.ninja prices: %d for type=%s", resp.status_code, item_type)
                        continue
                    data = resp.json()
                    for line in data.get("lines") or []:
                        name: str = line.get("name", "")
                        chaos: Optional[float] = line.get("chaosValue") or line.get("chaosEquivalent")
                        if name and chaos is not None:
                            prices[name] = float(chaos)
                except Exception as exc:
                    log.debug("poe.ninja prices error for %s: %s", item_type, exc)

        log.info("Economy prices: fetched %d items for league=%s", len(prices), league)
        await cache.set_json(cache_key, prices, ttl=3600)
        return prices

    async def fetch_unique_item_names(self, league: str, cache: Cache) -> list[str]:
        """
        Download all unique item names for the specified league.
        Uses the same poe.ninja itemoverview endpoint and caches the list.
        """
        cache_key = url_key(f"poeninja_unique_items_{league}")
        cached = await cache.get_json(cache_key)
        if cached is not None:
            log.info("Economy items: cache hit (%d unique items)", len(cached))
            return cached

        unique_names: set[str] = set()
        async with httpx.AsyncClient(
            headers={"User-Agent": _USER_AGENT},
            timeout=20,
            follow_redirects=True,
        ) as client:
            for item_type in [t for t in _ITEM_TYPES if t != "SkillGem"]:
                try:
                    resp = await client.get(
                        _BASE_URL,
                        params={"league": league, "type": item_type, "language": "en"},
                    )
                    if resp.status_code != 200:
                        log.debug("poe.ninja item list: %d for type=%s", resp.status_code, item_type)
                        continue
                    data = resp.json()
                    for line in data.get("lines") or []:
                        name: str = line.get("name", "")
                        if name:
                            unique_names.add(name)
                except Exception as exc:
                    log.debug("poe.ninja item list error for %s: %s", item_type, exc)

        item_list = sorted(unique_names)
        log.info("Economy items: fetched %d unique names for league=%s", len(item_list), league)
        await cache.set_json(cache_key, item_list, ttl=3600)
        return item_list

    def value_build(
        self,
        items: dict[ItemSlot, Item],
        prices: dict[str, float],
    ) -> EconomyStats:
        """
        Estimate total build cost in chaos orbs from item prices.

        Unique items: looked up by name in the prices dict.
        Rare/Magic items: estimated by item level tier.
        """
        total = 0.0
        item_costs: dict[str, float] = {}

        for slot, item in items.items():
            cost: float
            if item.rarity == "Unique":
                cost = prices.get(item.name, 0.0)
            elif item.rarity in ("Rare", "Magic"):
                cost = _approx_rare_value(item.item_level)
            else:
                continue

            if cost > 0:
                label = f"{slot.value}:{item.name}"
                item_costs[label] = cost
                total += cost
                item.chaos_value = cost

        tier = _cost_tier(total)
        return EconomyStats(
            total_cost_chaos=int(total),
            tier=tier,
        )


def _approx_rare_value(ilvl: int) -> float:
    for threshold, val in _RARE_VALUE_BY_ILVL:
        if ilvl >= threshold:
            return val
    return 1.0


def _cost_tier(chaos: float) -> str:
    if chaos < 50:
        return "budget"
    if chaos < 500:
        return "mid"
    if chaos < 5_000:
        return "high"
    return "mirror"
