"""Item models for ORACLE build analysis."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

_NUM_RE = re.compile(r"(?<![a-zA-Z%+])\d+\.?\d*(?![a-zA-Z%])")


class ItemSlot(str, Enum):
    HELM = "Helm"
    BODY = "BodyArmour"
    GLOVES = "Gloves"
    BOOTS = "Boots"
    WEAPON = "Weapon"
    OFFHAND = "Offhand"
    RING1 = "Ring"
    RING2 = "Ring2"
    AMULET = "Amulet"
    BELT = "Belt"
    FLASK1 = "Flask1"
    FLASK2 = "Flask2"
    FLASK3 = "Flask3"
    FLASK4 = "Flask4"
    FLASK5 = "Flask5"
    JEWEL = "Jewel"
    ABYSS_JEWEL = "AbyssJewel"


@dataclass
class ItemMod:
    text: str
    values: list[float] = field(default_factory=list)
    # "prefix" | "suffix" | "implicit" | "crafted" | "enchant" | "fractured" | "corrupted"
    mod_type: str = "explicit"

    @property
    def normalized(self) -> str:
        """Text with all numeric values replaced by '#' for frequency analysis."""
        return _NUM_RE.sub("#", self.text)


@dataclass
class ItemSocket:
    group: int              # socket group (linked sockets share group)
    colour: str             # "R" | "G" | "B" | "W" | "A"


@dataclass
class Item:
    name: str
    base_type: str
    rarity: str             # "Normal" | "Magic" | "Rare" | "Unique"
    slot: ItemSlot
    item_level: int = 0
    quality: int = 0
    links: int = 0          # number of links (0 = no links)
    sockets: list[ItemSocket] = field(default_factory=list)
    implicit_mods: list[ItemMod] = field(default_factory=list)
    explicit_mods: list[ItemMod] = field(default_factory=list)
    crafted_mods: list[ItemMod] = field(default_factory=list)
    enchant_mods: list[ItemMod] = field(default_factory=list)
    fractured_mods: list[ItemMod] = field(default_factory=list)
    corrupted: bool = False
    # poe.ninja price in chaos (if available)
    chaos_value: Optional[float] = None
    # Item influences: shaper, elder, crusader, hunter, redeemer, warlord
    influences: set[str] = field(default_factory=set)

    @property
    def all_mods(self) -> list[ItemMod]:
        return (
            self.implicit_mods
            + self.explicit_mods
            + self.crafted_mods
            + self.enchant_mods
            + self.fractured_mods
        )

    def find_mod(self, keyword: str) -> Optional[ItemMod]:
        """Return first mod whose text contains the keyword (case-insensitive)."""
        kw = keyword.lower()
        for mod in self.all_mods:
            if kw in mod.text.lower():
                return mod
        return None
