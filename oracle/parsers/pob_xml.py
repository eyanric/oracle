"""
Path of Building (PoB) XML decoder and parser for ORACLE.

PoB export format:
  - The "code" is a URL-safe base64 string
  - Decoded bytes are zlib-compressed XML
  - XML root is <PathOfBuilding> with child elements:
      <Build>        — character stats, main skill config, player stats
      <Skills>       — gem socket groups
      <Tree>         — passive tree node selections + jewel data
      <Items>        — equipped + socketed items
      <Config>       — build settings (enemy type, endgame boss, etc.)
      <Notes>        — player notes

Reference: PathOfBuildingCommunity/PathOfBuilding XML format
"""
from __future__ import annotations

import base64
import logging
import re
import zlib
from typing import Optional
from xml.etree import ElementTree as ET

from oracle.models.item import Item, ItemMod, ItemSlot, ItemSocket
from oracle.models.passive import PassiveNode, PassiveTree
from oracle.models.skill import SkillGem, SkillLink, SkillSetup
from oracle.models.metrics import DPSStats, SurvivabilityStats, SpeedStats

log = logging.getLogger(__name__)


# ── Public entry point ────────────────────────────────────────────────────────

def decode_pob_code(code: str) -> Optional[str]:
    """
    Decode a PoB export code (base64url + zlib) to an XML string.
    Returns None on decoding failure.
    """
    # Normalise: PoB uses URL-safe base64 sometimes, standard base64 other times
    code = code.strip()
    # Add padding if necessary
    pad = (4 - len(code) % 4) % 4
    code_padded = code + "=" * pad
    try:
        compressed = base64.b64decode(code_padded, altchars=b"-_", validate=False)
    except Exception:
        try:
            compressed = base64.b64decode(code_padded, validate=False)
        except Exception as exc:
            log.warning("PoB base64 decode failed: %s", exc)
            return None

    try:
        xml_bytes = zlib.decompress(compressed)
        return xml_bytes.decode("utf-8", errors="replace")
    except zlib.error as exc:
        log.warning("PoB zlib decompress failed: %s", exc)
        return None


class PoBParser:
    """
    Parses the XML content of a decoded PoB export into structured models.
    """

    def __init__(self, xml: str) -> None:
        try:
            self._root = ET.fromstring(xml)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid PoB XML: {exc}") from exc

    # ── Public methods ────────────────────────────────────────────────────────

    def parse_survivability(self) -> SurvivabilityStats:
        build = self._root.find("Build")
        if build is None:
            return SurvivabilityStats()

        def stat(name: str, default: float = 0.0) -> float:
            el = build.find(f"PlayerStat[@stat='{name}']")
            if el is not None:
                return float(el.get("value", default))
            return float(build.get(name, default))

        def stat_any(names: list[str], default: float = 0.0) -> float:
            for name in names:
                value = stat(name, default)
                if value:
                    return value
            return default

        life = int(stat("Life"))
        es = int(stat("EnergyShield"))
        armour = int(stat("Armour"))
        evasion = int(stat("Evasion"))
        ward = int(stat("Ward"))
        fire_res = int(stat("FireResist"))
        cold_res = int(stat("ColdResist"))
        lightning_res = int(stat("LightningResist"))
        chaos_res = int(stat("ChaosResist"))
        block = int(stat("BlockChance"))
        suppress = int(stat("SpellSuppressionChance"))
        endurance = int(stat("EnduranceChargesMax"))

        s = SurvivabilityStats(
            life=life,
            energy_shield=es,
            armour=armour,
            evasion=evasion,
            ward=ward,
            fire_res=fire_res,
            cold_res=cold_res,
            lightning_res=lightning_res,
            chaos_res=chaos_res,
            block_chance=block,
            spell_suppress=suppress,
            endurance_charges_max=endurance,
        )

        ehp = stat_any([
            "EffectiveHitPool",
            "TotalHitPool",
            "TotalEffectiveHitPool",
            "EffectiveHP",
            "EffectiveHitPoolCombat",
        ])
        s.effective_hp = ehp if ehp else s.compute_effective_hp()
        return s

    def parse_dps(self) -> DPSStats:
        build = self._root.find("Build")
        if build is None:
            return DPSStats()

        def stat(name: str, default: float = 0.0) -> float:
            el = build.find(f"PlayerStat[@stat='{name}']")
            if el is not None:
                return float(el.get("value", default))
            return float(build.get(name, default))

        # Detect main skill from PoB config
        main_skill_name = build.get("mainSkill", "")
        # PoB stores the active skill index in mainSkill (1-based)
        # Better to get the name from the skill sockets
        if not main_skill_name:
            main_skill_name = self._get_main_skill_name()

        # Try various DPS stats
        skill_dps = stat("SkillDPS")
        if skill_dps == 0:
            skill_dps = stat("TotalDPS")
        if skill_dps == 0:
            skill_dps = stat("CombinedDPS")

        ignite = stat("IgniteDPS")
        bleed = stat("BleedDPS")
        poison = stat("PoisonDPS")
        attacks = stat("Speed")
        cast_speed = stat("CastSpeed")

        return DPSStats(
            main_skill_dps=skill_dps,
            main_skill_name=main_skill_name,
            ignite_dps=ignite,
            bleed_dps=bleed,
            poison_dps=poison,
            hits_per_second=max(attacks, cast_speed),
        )

    def parse_speed(self) -> SpeedStats:
        build = self._root.find("Build")
        if build is None:
            return SpeedStats()

        def stat(name: str, default: float = 0.0) -> float:
            el = build.find(f"PlayerStat[@stat='{name}']")
            if el is not None:
                return float(el.get("value", default))
            return float(build.get(name, default))

        ms_pct = stat("MovementSpeed")
        cast_speed = stat("CastSpeed")
        attack_speed = stat("AttackSpeed")

        # Check if there's a movement skill in any gem setup
        has_movement = self._has_movement_skill()

        return SpeedStats(
            movement_speed_pct=ms_pct,
            cast_speed=cast_speed,
            attack_speed=attack_speed,
            has_movement_skill=has_movement,
        )

    def parse_skills(self) -> SkillSetup:
        skills_el = self._root.find("Skills")
        if skills_el is None:
            return SkillSetup()

        links: list[SkillLink] = []
        for sg in skills_el.findall("Skill"):
            enabled = sg.get("enabled", "true").lower() == "true"
            if not enabled:
                continue
            slot = sg.get("slot", "")
            gems: list[SkillGem] = []
            for gem_el in sg.findall("Gem"):
                gem_name = gem_el.get("nameSpec", gem_el.get("skillId", ""))
                if not gem_name:
                    continue
                is_support = gem_el.get("gemId", "").startswith("Support") or gem_el.get("support", "false").lower() == "true"
                is_vaal = gem_name.startswith("Vaal ")
                try:
                    level = int(gem_el.get("level", "20"))
                    quality = int(gem_el.get("quality", "0"))
                except ValueError:
                    level, quality = 20, 0
                quality_type = gem_el.get("qualityId", "Default")
                gems.append(SkillGem(
                    name=gem_name,
                    level=level,
                    quality=quality,
                    quality_type=quality_type,
                    is_support=is_support,
                    is_vaal=is_vaal,
                ))
            if gems:
                links.append(SkillLink(gems=gems, slot=slot, links=len(gems)))

        return SkillSetup(links=links)

    def parse_passive_tree(self) -> PassiveTree:
        tree_el = self._root.find("Tree")
        if tree_el is None:
            return PassiveTree()

        # Spec node with the active tree version
        spec = tree_el.find("Spec")
        if spec is None:
            spec = tree_el

        nodes_str = spec.get("nodes", "")
        node_ids: list[int] = []
        if nodes_str:
            for tok in nodes_str.split(","):
                tok = tok.strip()
                if tok.isdigit():
                    node_ids.append(int(tok))

        version = spec.get("treeVersion", tree_el.get("activeSpec", ""))
        class_id = int(spec.get("classId", "0"))
        ascendancy_id = int(spec.get("ascendClassId", "0"))

        return PassiveTree(
            version=version,
            class_id=class_id,
            ascendancy_id=ascendancy_id,
            allocated_nodes=node_ids,
        )

    def parse_items(self) -> dict[ItemSlot, Item]:
        items_el = self._root.find("Items")
        if items_el is None:
            return {}

        slot_map: dict[str, ItemSlot] = {
            "Weapon 1": ItemSlot.WEAPON,
            "Weapon 2": ItemSlot.OFFHAND,
            "Helm": ItemSlot.HELM,
            "Body Armour": ItemSlot.BODY,
            "Gloves": ItemSlot.GLOVES,
            "Boots": ItemSlot.BOOTS,
            "Ring 1": ItemSlot.RING1,
            "Ring 2": ItemSlot.RING2,
            "Amulet": ItemSlot.AMULET,
            "Belt": ItemSlot.BELT,
        }
        flask_slots = [
            "Flask 1", "Flask 2", "Flask 3", "Flask 4", "Flask 5",
        ]
        flask_enum = [
            ItemSlot.FLASK1, ItemSlot.FLASK2, ItemSlot.FLASK3,
            ItemSlot.FLASK4, ItemSlot.FLASK5,
        ]

        # Build item id → slot from <ItemSet>
        id_to_slot: dict[str, ItemSlot] = {}
        item_set = items_el.find("ItemSet")
        if item_set is not None:
            for slot_el in item_set.findall("Slot"):
                slot_name = slot_el.get("name", "")
                item_id = slot_el.get("itemId", "")
                if not item_id or item_id == "0":
                    continue
                for flask_i, fname in enumerate(flask_slots):
                    if slot_name.lower() == fname.lower():
                        id_to_slot[item_id] = flask_enum[flask_i]
                        break
                else:
                    for raw_slot, enum_slot in slot_map.items():
                        if slot_name.lower() == raw_slot.lower():
                            id_to_slot[item_id] = enum_slot
                            break

        result: dict[ItemSlot, Item] = {}
        for item_el in items_el.findall("Item"):
            item_id = item_el.get("id", "")
            slot = id_to_slot.get(item_id)
            if slot is None:
                continue
            item = self._parse_item_element(item_el, slot)
            if item:
                result[slot] = item

        return result

    def parse_equipped_item_names(self) -> list[str]:
        items_el = self._root.find("Items")
        if items_el is None:
            return []

        item_set = items_el.find("ItemSet")
        if item_set is None:
            return []

        equipped_ids: list[str] = []
        for slot_el in item_set.findall("Slot"):
            item_id = slot_el.get("itemId", "")
            if item_id and item_id != "0":
                equipped_ids.append(item_id)

        item_by_id: dict[str, ET.Element] = {
            item_el.get("id", ""): item_el
            for item_el in items_el.findall("Item")
            if item_el.get("id", "")
        }

        names: list[str] = []
        for item_id in equipped_ids:
            item_el = item_by_id.get(item_id)
            if item_el is None:
                continue
            name, base_type = self._extract_item_name_base(item_el)
            if name:
                names.append(name)
            if base_type and base_type != name:
                names.append(base_type)

        return names

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _get_main_skill_name(self) -> str:
        """Extract the name of the selected main skill from the PoB config."""
        skills_el = self._root.find("Skills")
        if skills_el is None:
            return ""
        main_idx = int(skills_el.get("mainActiveSkillCalcs", skills_el.get("mainActiveSkill", "1"))) - 1

        # Find enabled skill groups
        enabled_skills = [sg for sg in skills_el.findall("Skill") if sg.get("enabled", "true").lower() == "true"]
        if not enabled_skills or main_idx >= len(enabled_skills):
            if enabled_skills:
                sg = enabled_skills[0]
            else:
                return ""
        else:
            sg = enabled_skills[main_idx]

        # Get first active gem in that socket group
        for gem_el in sg.findall("Gem"):
            is_support = gem_el.get("support", "false").lower() == "true"
            if not is_support:
                return gem_el.get("nameSpec", gem_el.get("skillId", ""))
        return ""

    def _has_movement_skill(self) -> bool:
        movement_skills = {
            "flame dash", "dash", "blink arrow", "lightning warp",
            "leap slam", "whirling blades", "shield charge", "frost blink",
            "smoke mine", "portal", "stampede",
        }
        skills_el = self._root.find("Skills")
        if skills_el is None:
            return False
        for sg in skills_el.findall("Skill"):
            for gem_el in sg.findall("Gem"):
                name = gem_el.get("nameSpec", "").lower()
                if any(ms in name for ms in movement_skills):
                    return True
        return False

    @staticmethod
    def _extract_item_name_base(item_el: ET.Element) -> tuple[str, str]:
        text = (item_el.text or "").strip()
        if not text:
            return "", ""

        lines = [l.rstrip() for l in text.splitlines()]
        name = ""
        base_type = ""

        i = 0
        while i < len(lines):
            line = lines[i]
            low = line.lower()
            if low.startswith("rarity:"):
                i += 1
                if i < len(lines) and lines[i] and not lines[i].startswith("{"):
                    name = lines[i]
                    i += 1
                if i < len(lines) and lines[i] and not lines[i].startswith("{") and not lines[i].startswith("Item Level"):
                    base_type = lines[i]
                break
            i += 1

        if not name and lines:
            # Fallback for malformed/atypical items where Rarity line is absent.
            for line in lines:
                if line and not line.startswith("{") and line != "--------":
                    name = line
                    break

        if not base_type:
            base_type = name

        return name, base_type

    @staticmethod
    def _parse_item_element(item_el: ET.Element, slot: ItemSlot) -> Optional[Item]:
        """Parse a PoB <Item> element into an Item model."""
        # PoB item text is stored as the text content of the element
        text = (item_el.text or "").strip()
        if not text:
            return None

        lines = [l.rstrip() for l in text.splitlines()]

        # Header lines typically include rarity + name + base type.
        name, base_type = PoBParser._extract_item_name_base(item_el)
        rarity = "Normal"
        ilvl = 0
        quality = 0
        corrupted = False
        implicits: list[ItemMod] = []
        explicits: list[ItemMod] = []
        crafted: list[ItemMod] = []
        enchants: list[ItemMod] = []

        property_prefixes = {
            "armour:",
            "evasion rating:",
            "energy shield:",
            "ward:",
            "physical damage:",
            "elemental damage:",
            "critical strike chance:",
            "attacks per second:",
            "weapon range:",
        }
        meta_prefixes = {
            "rarity:",
            "quality:",
            "item level:",
            "levelreq:",
            "level req:",
            "class:",
            "sockets:",
            "implicits:",
            "prefixes:",
            "suffixes:",
            "unique id:",
        }

        i = 0
        while i < len(lines):
            line = lines[i]
            low = line.lower()

            if low.startswith("rarity:"):
                rarity = line.split(":", 1)[1].strip().title()
                i += 1
                # Next line(s) are name / base type
                if i < len(lines) and lines[i] and not lines[i].startswith("{"):
                    name = lines[i]
                    i += 1
                if i < len(lines) and lines[i] and not lines[i].startswith("{") and not lines[i].startswith("Item Level"):
                    base_type = lines[i]
                    i += 1
            elif low.startswith("item level:"):
                try:
                    ilvl = int(line.split(":")[1].strip())
                except ValueError:
                    pass
                i += 1
            elif low.startswith("quality:"):
                try:
                    quality = int(re.sub(r"[^0-9]", "", line.split(":")[1]))
                except ValueError:
                    pass
                i += 1
            elif line == "Corrupted":
                corrupted = True
                i += 1
            elif line == "--------":
                # Separator — transition from implicit to explicit mods
                i += 1
            elif "{crafted}" in line:
                crafted.append(ItemMod(text=line.replace("{crafted}", "").strip(), mod_type="crafted"))
                i += 1
            elif "{enchant}" in line:
                enchants.append(ItemMod(text=line.replace("{enchant}", "").strip(), mod_type="enchant"))
                i += 1
            elif "{fractured}" in line:
                # Count as explicit but mark
                explicits.append(ItemMod(text=line.replace("{fractured}", "").strip(), mod_type="fractured"))
                i += 1
            elif low.startswith("requires "):
                i += 1
            elif any(low.startswith(p) for p in meta_prefixes):
                i += 1
            elif any(low.startswith(p) for p in property_prefixes):
                i += 1
            elif line and not line.startswith("{") and not low.startswith("sockets"):
                # Any other non-empty line that isn't a flag is a mod
                if not base_type:
                    # Still reading header — skip
                    i += 1
                    continue
                explicits.append(ItemMod(text=line, mod_type="explicit"))
                i += 1
            else:
                i += 1

        if not name and not base_type:
            return None

        return Item(
            name=name or base_type,
            base_type=base_type or name,
            rarity=rarity,
            slot=slot,
            item_level=ilvl,
            quality=quality,
            implicit_mods=implicits,
            explicit_mods=explicits,
            crafted_mods=crafted,
            enchant_mods=enchants,
            corrupted=corrupted,
        )
