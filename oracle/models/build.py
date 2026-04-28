"""Core Build model for ORACLE — aggregates all parsed data for one character."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from oracle.models.item import Item, ItemSlot
from oracle.models.passive import PassiveTree
from oracle.models.skill import SkillSetup
from oracle.models.metrics import BuildScore, SurvivabilityStats, DPSStats, SpeedStats, EconomyStats


@dataclass
class BuildEntry:
    """Raw fetch record from poe.ninja ladder — minimal data before full analysis."""
    character_name: str
    account_name: str
    character_class: str
    level: int
    rank: int
    league: str
    experience: int = 0
    # PoB code (base64+zlib) if available
    pob_code: str = ""
    # URL to pobb.in or pastebin if available
    pob_url: str = ""
    # Twitch username if streaming
    twitch: str = ""
    # poe.ninja profile URL
    ninja_url: str = ""


@dataclass
class Build:
    """Fully resolved build with all parsed data."""
    entry: BuildEntry

    # Parsed from PoB XML or GGG API
    passive_tree: Optional[PassiveTree] = None
    skills: Optional[SkillSetup] = None
    items: dict[ItemSlot, Item] = field(default_factory=dict)
    equipped_item_names: list[str] = field(default_factory=list)

    # Stats computed from PoB XML
    surv_stats: Optional[SurvivabilityStats] = None
    dps_stats: Optional[DPSStats] = None
    speed_stats: Optional[SpeedStats] = None
    econ_stats: Optional[EconomyStats] = None

    # Computed scoring result
    score: Optional[BuildScore] = None

    # Raw PoB XML string (for debugging / re-parse)
    pob_xml: str = ""

    # Any errors that occurred during parsing
    parse_errors: list[str] = field(default_factory=list)

    # pob-mcp analysis results (populated by enrich_builds_with_mcp)
    keystones: list[str] = field(default_factory=list)           # keystone names from passive tree
    tree_efficiency: float = 0.0                                  # pathing efficiency 0.0–1.0
    validation_score: float = 0.0                                 # pob-mcp build health 0.0–10.0
    validation_issues: list[str] = field(default_factory=list)   # critical issue titles
    validation_warnings: list[str] = field(default_factory=list) # warning titles
    mcp_enriched: bool = False

    @property
    def character_name(self) -> str:
        return self.entry.character_name

    @property
    def account_name(self) -> str:
        return self.entry.account_name

    @property
    def has_pob(self) -> bool:
        return bool(self.pob_xml or self.entry.pob_code)

    @property
    def main_skill_name(self) -> str:
        if self.dps_stats:
            return self.dps_stats.main_skill_name
        if self.skills:
            main = next(
                (link.main_skill for link in self.skills.links if link.main_skill),
                None,
            )
            if main:
                return main.name
        return ""

    def get_item(self, slot: ItemSlot) -> Optional[Item]:
        return self.items.get(slot)

    def unique_items(self) -> list[Item]:
        return [item for item in self.items.values() if item.rarity == "Unique"]
