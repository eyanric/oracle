"""Build scoring metric models for ORACLE."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SurvivabilityStats:
    life: int = 0
    energy_shield: int = 0
    mana: int = 0
    armour: int = 0
    evasion: int = 0
    ward: int = 0
    fire_res: int = 0
    cold_res: int = 0
    lightning_res: int = 0
    chaos_res: int = 0
    endurance_charges_max: int = 0
    block_chance: int = 0
    spell_suppress: int = 0
    # Effective HP considering defences
    effective_hp: float = 0.0

    @property
    def max_res_sum(self) -> int:
        return self.fire_res + self.cold_res + self.lightning_res

    def compute_effective_hp(self) -> float:
        """Rough EHP estimate. Used when PoB-specific effective hit pool data is unavailable."""
        base = max(self.life, self.energy_shield)
        if self.armour > 0:
            # Armour reduces phys hits; approximate 10k phys hit mitigation
            mitigation = self.armour / (self.armour + 10_000)
            base = base / (1 - mitigation)
        return base


@dataclass
class DPSStats:
    main_skill_dps: float = 0.0         # PoB-computed DPS
    main_skill_name: str = ""
    # DoT builds
    ignite_dps: float = 0.0
    bleed_dps: float = 0.0
    poison_dps: float = 0.0
    # Cast/attack speed
    hits_per_second: float = 0.0
    # Whether this is an AoE build
    is_aoe: bool = True

    @property
    def effective_dps(self) -> float:
        """Best DPS metric for this build type."""
        dot = self.ignite_dps + self.bleed_dps + self.poison_dps
        return max(self.main_skill_dps, dot)


@dataclass
class SpeedStats:
    movement_speed_pct: float = 0.0     # % increased
    cast_speed: float = 0.0             # casts/second
    attack_speed: float = 0.0           # attacks/second
    has_movement_skill: bool = False


@dataclass
class EconomyStats:
    total_cost_chaos: float = 0.0       # Sum of all items' poe.ninja value
    key_unique_costs: dict[str, float] = field(default_factory=dict)
    # Tier: "budget" | "mid" | "expensive" | "mirror"
    tier: str = "mid"

    def compute_tier(self) -> str:
        c = self.total_cost_chaos
        if c < 50:
            return "budget"
        if c < 500:
            return "mid"
        if c < 5_000:
            return "expensive"
        return "mirror"


@dataclass
class BuildScore:
    """Final computed score for a single build."""
    character_name: str
    account_name: str
    rank: int = 0
    # Component scores 0.0–1.0
    survivability: float = 0.0
    dps: float = 0.0
    speed: float = 0.0
    consistency: float = 0.0
    mcp_quality: float = 0.0
    # Weighted composite
    total: float = 0.0
    # Raw stats
    surv_stats: Optional[SurvivabilityStats] = None
    dps_stats: Optional[DPSStats] = None
    speed_stats: Optional[SpeedStats] = None
    econ_stats: Optional[EconomyStats] = None
    pob_available: bool = False

    def score_summary(self) -> str:
        return (
            f"{self.character_name} ({self.account_name}) "
            f"| Total: {self.total:.3f} "
            f"| Surv: {self.survivability:.2f} "
            f"| DPS: {self.dps:.2f} "
            f"| Speed: {self.speed:.2f}"
        )
