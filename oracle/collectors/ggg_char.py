"""
GGG public character-window API client for ORACLE.

Uses the legacy character-window endpoint (no OAuth required for public profiles).
Retrieves items, socketed gems (skills), and passive hashes for a character.

Endpoints:
  GET https://www.pathofexile.com/character-window/get-items
      ?accountName={account}&character={char}&realm=pc
  GET https://www.pathofexile.com/character-window/get-passives
      ?accountName={account}&character={char}&realm=pc&reqData=1

Rate limit: we enforce 1.2 s between requests and cap concurrency at 5.
Private profiles return HTTP 403 — those builds are silently skipped.
"""
from __future__ import annotations

import asyncio
import logging
import re
from collections import defaultdict
from typing import Optional

import httpx

from oracle.db.cache import Cache, url_key
from oracle.models.build import Build
from oracle.models.item import Item, ItemMod, ItemSlot, ItemSocket
from oracle.models.metrics import DPSStats, SpeedStats, SurvivabilityStats
from oracle.models.passive import PassiveTree
from oracle.models.skill import SkillGem, SkillLink, SkillSetup

log = logging.getLogger(__name__)

_ITEMS_URL = "https://www.pathofexile.com/character-window/get-items"
_PASSIVES_URL = "https://www.pathofexile.com/character-window/get-passives"
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
_DEFAULT_DELAY = 1.2  # seconds between requests

_RARITY_MAP = {0: "Normal", 1: "Magic", 2: "Rare", 3: "Unique", 9: "Normal"}
_SLOT_MAP: dict[str, ItemSlot] = {
    "Helm": ItemSlot.HELM,
    "BodyArmour": ItemSlot.BODY,
    "Gloves": ItemSlot.GLOVES,
    "Boots": ItemSlot.BOOTS,
    "Weapon": ItemSlot.WEAPON,
    "Weapon2": ItemSlot.WEAPON,
    "Offhand": ItemSlot.OFFHAND,
    "Offhand2": ItemSlot.OFFHAND,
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
_MOVEMENT_SKILLS = frozenset(
    "flame dash|dash|blink arrow|lightning warp|leap slam|"
    "whirling blades|shield charge|frost blink|smoke mine|"
    "frostblink|stampede".split("|")
)
_CLASS_BASE_LIFE: dict[str, int] = {
    "Marauder": 1200, "Juggernaut": 1200, "Berserker": 1200, "Chieftain": 1200,
    "Duelist": 1100, "Slayer": 1100, "Gladiator": 1100, "Champion": 1100,
    "Ranger": 900, "Deadeye": 900, "Raider": 900, "Pathfinder": 900,
    "Shadow": 950, "Assassin": 950, "Saboteur": 950, "Trickster": 950,
    "Witch": 850, "Necromancer": 850, "Elementalist": 850, "Occultist": 850,
    "Templar": 1000, "Inquisitor": 1000, "Hierophant": 1000, "Guardian": 1000,
    "Scion": 1000, "Ascendant": 1000,
}


def _parse_num(text: str) -> float:
    m = re.search(r"[\d.]+", text.replace(",", ""))
    return float(m.group()) if m else 0.0


def _parse_mod_list(lst: list | None, mod_type: str) -> list[ItemMod]:
    out: list[ItemMod] = []
    for entry in (lst or []):
        text = entry if isinstance(entry, str) else ""
        if not text:
            continue
        values = [float(x) for x in re.findall(r"[\d.]+", text.replace(",", ""))]
        out.append(ItemMod(text=text, values=values, mod_type=mod_type))
    return out


class GGGCharacterClient:
    """Fetches and parses GGG character-window data into ORACLE Build objects."""

    def __init__(self, cache: Cache, request_delay: float = _DEFAULT_DELAY) -> None:
        self._cache = cache
        self._delay = request_delay
        self._last_request: float = 0.0

    async def enrich_build(self, build: Build) -> None:
        """
        Fetch items and passives for *build* and populate its stat fields in-place.
        Silently skips if account name is unknown or the profile is private (403).
        """
        account = build.entry.account_name
        character = build.entry.character_name
        if not account:
            return

        items_payload = await self._fetch_items(account, character)
        if items_payload is not None:
            raw_items: list[dict] = items_payload.get("items") or []
            build.items = _parse_items(raw_items)
            build.skills = _extract_skills(raw_items)
            char_info: dict = items_payload.get("character") or {}
            if char_info:
                if not build.entry.character_class and char_info.get("class"):
                    build.entry.character_class = char_info["class"]
                if not build.entry.level and char_info.get("level"):
                    build.entry.level = char_info["level"]

        passives_payload = await self._fetch_passives(account, character)
        if passives_payload is not None:
            build.passive_tree = _parse_passives(passives_payload)

        if build.items:
            build.surv_stats = _estimate_survivability(build)
            build.dps_stats = _estimate_dps(build)
            build.speed_stats = _estimate_speed(build)

    async def enrich_many(self, builds: list[Build], concurrency: int = 5) -> None:
        """Enrich a batch of builds with bounded concurrency."""
        sem = asyncio.Semaphore(concurrency)

        async def _one(b: Build) -> None:
            async with sem:
                try:
                    await self.enrich_build(b)
                except Exception as exc:
                    log.debug("Enrichment failed for %s/%s: %s",
                              b.entry.account_name, b.entry.character_name, exc)

        await asyncio.gather(*[_one(b) for b in builds])

    # ── HTTP fetchers ─────────────────────────────────────────────────────────

    async def _fetch_items(self, account: str, character: str) -> Optional[dict]:
        key = url_key(f"ggg_items_v3_{account}_{character}")
        cached = await self._cache.get_json(key)
        if cached is not None:
            return cached
        data = await self._get(_ITEMS_URL, {
            "accountName": account, "character": character, "realm": "pc",
        })
        if data is not None:
            await self._cache.set_json(key, data, ttl=3600)
        return data

    async def _fetch_passives(self, account: str, character: str) -> Optional[dict]:
        key = url_key(f"ggg_passives_v3_{account}_{character}")
        cached = await self._cache.get_json(key)
        if cached is not None:
            return cached
        data = await self._get(_PASSIVES_URL, {
            "accountName": account, "character": character, "realm": "pc", "reqData": "1",
        })
        if data is not None:
            await self._cache.set_json(key, data, ttl=3600)
        return data

    async def _get(self, url: str, params: dict) -> Optional[dict]:
        now = asyncio.get_event_loop().time()
        gap = self._delay - (now - self._last_request)
        if gap > 0:
            await asyncio.sleep(gap)
        try:
            async with httpx.AsyncClient(
                headers={"User-Agent": _USER_AGENT},
                timeout=20,
                follow_redirects=True,
            ) as client:
                resp = await client.get(url, params=params)
                self._last_request = asyncio.get_event_loop().time()
                if resp.status_code == 403:
                    log.debug("GGG 403 (private): %s", params.get("character"))
                    return None
                if resp.status_code != 200:
                    log.debug("GGG %d for %s", resp.status_code, params.get("character"))
                    return None
                return resp.json()
        except Exception as exc:
            log.debug("GGG request error for %s: %s", params.get("character"), exc)
            return None


# ── Parsing helpers (module-level so they can be tested independently) ────────

def _parse_items(raw_items: list[dict]) -> dict[ItemSlot, Item]:
    result: dict[ItemSlot, Item] = {}
    for raw in raw_items:
        inv_id: str = raw.get("inventoryId", "")
        slot = _SLOT_MAP.get(inv_id)
        if slot is None:
            continue

        # Sockets and max link group
        sockets: list[ItemSocket] = []
        for s in raw.get("sockets") or []:
            sockets.append(ItemSocket(group=s.get("group", 0), colour=s.get("sColour", "W")))
        links = 0
        if sockets:
            groups: dict[int, int] = defaultdict(int)
            for s in sockets:
                groups[s.group] += 1
            links = max(groups.values())

        # Influences
        influences: set[str] = set()
        for inf in ("shaper", "elder", "crusader", "hunter", "redeemer", "warlord"):
            if raw.get("influences", {}).get(inf):
                influences.add(inf)

        name: str = raw.get("name", "").strip()
        base_type: str = raw.get("typeLine", raw.get("baseType", "")).strip()
        if not name:
            name = base_type

        try:
            quality = int(str(raw.get("quality", "0")).replace("%", "").strip() or 0)
        except ValueError:
            quality = 0

        item = Item(
            name=name or base_type,
            base_type=base_type or name,
            rarity=_RARITY_MAP.get(raw.get("frameType", 0), "Normal"),
            slot=slot,
            item_level=raw.get("ilvl", 0),
            quality=quality,
            links=links,
            sockets=sockets,
            implicit_mods=_parse_mod_list(raw.get("implicitMods"), "implicit"),
            explicit_mods=_parse_mod_list(raw.get("explicitMods"), "explicit"),
            crafted_mods=_parse_mod_list(raw.get("craftedMods"), "crafted"),
            enchant_mods=_parse_mod_list(raw.get("enchantMods"), "enchant"),
            fractured_mods=_parse_mod_list(raw.get("fracturedMods"), "fractured"),
            corrupted=raw.get("corrupted", False),
            influences=influences,
        )
        result[slot] = item
    return result


def _extract_skills(raw_items: list[dict]) -> SkillSetup:
    """Build a SkillSetup from socketed gem data in each item's socketedItems list."""
    _EQUIP_SLOTS = {"Helm", "BodyArmour", "Gloves", "Boots", "Weapon", "Offhand"}
    GEM_FRAME = 4  # frameType for skill gems

    links_list: list[SkillLink] = []
    for raw in raw_items:
        inv_id: str = raw.get("inventoryId", "")
        if inv_id not in _EQUIP_SLOTS:
            continue
        socketed: list[dict] = raw.get("socketedItems") or []
        if not socketed:
            continue

        # Group by socket group
        groups: dict[int, list[dict]] = defaultdict(list)
        for gem in socketed:
            groups[gem.get("socket", 0)].append(gem)

        for group_items in groups.values():
            gems: list[SkillGem] = []
            for g in group_items:
                if g.get("frameType") != GEM_FRAME:
                    continue
                props = {p["name"]: p.get("values", []) for p in g.get("properties") or []}
                level = 20
                quality = 0
                if "Level" in props and props["Level"]:
                    try:
                        level = int(str(props["Level"][0][0]).split()[0])
                    except (ValueError, IndexError, TypeError):
                        pass
                if "Quality" in props and props["Quality"]:
                    try:
                        quality = int(
                            str(props["Quality"][0][0])
                            .replace("+", "")
                            .replace("%", "")
                        )
                    except (ValueError, IndexError, TypeError):
                        pass
                gem_name: str = g.get("typeLine") or g.get("name") or ""
                is_support: bool = bool(g.get("support", False))
                is_vaal: bool = gem_name.startswith("Vaal ")
                gems.append(SkillGem(
                    name=gem_name,
                    level=level,
                    quality=quality,
                    quality_type="Default",
                    is_support=is_support,
                    is_vaal=is_vaal,
                ))
            if gems:
                links_list.append(SkillLink(
                    gems=gems,
                    slot=inv_id,
                    links=len(gems),
                ))

    return SkillSetup(links=links_list)


def _parse_passives(data: dict) -> PassiveTree:
    hashes: list[int] = data.get("hashes") or []
    return PassiveTree(allocated_nodes=list(hashes))


def _estimate_survivability(build: Build) -> SurvivabilityStats:
    life = 0
    es = 0
    armour = 0
    evasion = 0
    fire_res = cold_res = lightning_res = chaos_res = 0

    for item in build.items.values():
        for mod in item.all_mods:
            txt = mod.text.lower()
            val = int(_parse_num(mod.text))
            if "to maximum life" in txt and "regenerate" not in txt and "flask" not in txt:
                life += val
            elif "to maximum energy shield" in txt:
                es += val
            elif "to armour" in txt:
                armour += val
            elif "to evasion" in txt:
                evasion += val
            elif "to fire resistance" in txt:
                fire_res += val
            elif "to cold resistance" in txt:
                cold_res += val
            elif "to lightning resistance" in txt:
                lightning_res += val
            elif "to chaos resistance" in txt:
                chaos_res += val
            elif "to all elemental resistances" in txt:
                fire_res += val
                cold_res += val
                lightning_res += val
            elif "to all resistances" in txt:
                fire_res += val
                cold_res += val
                lightning_res += val
                chaos_res += val
            elif "increased maximum life" in txt:
                pass  # % increases can't be summed without base

    base_life = _CLASS_BASE_LIFE.get(build.entry.character_class, 1000)
    # Level scaling: roughly +12 life per level above 1
    level = build.entry.level or 80
    level_life = max(0, (level - 1) * 12)
    total_life = base_life + level_life + life

    s = SurvivabilityStats(
        life=total_life,
        energy_shield=es,
        armour=armour,
        evasion=evasion,
        fire_res=min(fire_res, 90),
        cold_res=min(cold_res, 90),
        lightning_res=min(lightning_res, 90),
        chaos_res=chaos_res,
    )
    s.effective_hp = s.compute_effective_hp()
    return s


def _estimate_dps(build: Build) -> DPSStats:
    main_skill = ""
    if build.skills:
        # Find the largest link group with an active skill as main
        best_link: Optional[SkillLink] = None
        best_count = 0
        for link in build.skills.links:
            if link.active_gems and len(link.gems) > best_count:
                best_count = len(link.gems)
                best_link = link
        if best_link and best_link.main_skill:
            main_skill = best_link.main_skill.name
    return DPSStats(
        main_skill_name=main_skill,
        main_skill_dps=0.0,  # Cannot compute without PoB simulation
    )


def _estimate_speed(build: Build) -> SpeedStats:
    ms_pct = 0.0
    has_movement = False

    if build.skills:
        has_movement = any(
            ms_name in gem.name.lower()
            for link in build.skills.links
            for gem in link.gems
            for ms_name in _MOVEMENT_SKILLS
        )

    for item in build.items.values():
        if item.slot == ItemSlot.BOOTS:
            for mod in item.all_mods:
                if "movement speed" in mod.text.lower():
                    ms_pct += _parse_num(mod.text)
            break

    return SpeedStats(movement_speed_pct=ms_pct, has_movement_skill=has_movement)
