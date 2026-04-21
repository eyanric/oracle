"""Passive tree models for ORACLE."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PassiveNode:
    id: int                 # Node hash (GGG passive tree format)
    name: str = ""
    is_keystone: bool = False
    is_notable: bool = False
    is_ascendancy: bool = False
    is_mastery: bool = False
    ascendancy_name: str = ""   # Which ascendancy this belongs to (if any)
    stats: list[str] = field(default_factory=list)


@dataclass
class PassiveTree:
    """Represents a character's passive skill tree selection."""
    version: str = ""                   # Tree version, e.g. "3.25"
    class_id: int = 0
    ascendancy_id: int = 0
    allocated_nodes: list[int] = field(default_factory=list)   # node hashes
    # Enriched after looking up node data
    node_info: dict[int, PassiveNode] = field(default_factory=dict)

    @property
    def keystones(self) -> list[PassiveNode]:
        return [n for n in self.node_info.values() if n.is_keystone]

    @property
    def notables(self) -> list[PassiveNode]:
        return [n for n in self.node_info.values() if n.is_notable]

    @property
    def ascendancy_nodes(self) -> list[PassiveNode]:
        return [n for n in self.node_info.values() if n.is_ascendancy]

    def has_keystone(self, name: str) -> bool:
        return any(n.name.lower() == name.lower() for n in self.keystones)
