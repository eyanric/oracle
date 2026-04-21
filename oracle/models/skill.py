"""Skill gem models for ORACLE."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SkillGem:
    name: str
    level: int = 20
    quality: int = 20
    quality_type: str = "Default"   # "Default" | "Anomalous" | "Divergent" | "Phantasmal"
    is_support: bool = False
    is_vaal: bool = False
    is_active: bool = True          # In a linked socket group that is active


@dataclass
class SkillLink:
    """A group of linked sockets containing a skill setup."""
    gems: list[SkillGem] = field(default_factory=list)
    slot: str = ""                   # Item slot this link is in (helm, body, etc.)
    links: int = 0

    @property
    def active_gems(self) -> list[SkillGem]:
        return [g for g in self.gems if not g.is_support]

    @property
    def support_gems(self) -> list[SkillGem]:
        return [g for g in self.gems if g.is_support]

    @property
    def main_skill(self) -> SkillGem | None:
        acts = self.active_gems
        return acts[0] if acts else None


@dataclass
class SkillSetup:
    """All skill links for a build."""
    links: list[SkillLink] = field(default_factory=list)

    def find_skill(self, name: str) -> SkillLink | None:
        """Find the skill link containing a gem with this name."""
        name_lower = name.lower()
        for link in self.links:
            for gem in link.gems:
                if name_lower in gem.name.lower():
                    return link
        return None

    @property
    def all_gems(self) -> list[SkillGem]:
        return [g for link in self.links for g in link.gems]

    def gem_names(self) -> list[str]:
        return [g.name for g in self.all_gems]
