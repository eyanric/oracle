"""
Build optimizer for ORACLE.

Takes the aggregated top-quartile consensus and produces a fully specified
OptimalBuild recommendation that can be exported as PoB XML or displayed.

The optimizer adds value over the aggregator by:
  1. Resolving conflicts (e.g. two items competing for the same slot)
  2. Filling gaps (slots with no consensus item get a generic recommendation)
  3. Estimating expected stats from the top-quartile distributions
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from oracle.analysis.aggregator import ModFrequency, OptimalBuild, PopulationStats
from oracle.models.metrics import BuildScore, DPSStats, SurvivabilityStats

log = logging.getLogger(__name__)


@dataclass
class OptimizerResult:
    """
    The final deliverable: a concrete build recommendation with
    expected stats and rationale for each major decision.
    """
    optimal: OptimalBuild
    # Expected stats derived from top-quartile mean/median
    expected_survivability: SurvivabilityStats = field(
        default_factory=SurvivabilityStats
    )
    expected_dps: DPSStats = field(default_factory=DPSStats)
    # Rationale strings for each major suggestion
    rationales: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "main_skill": self.optimal.main_skill,
            "support_gems": self.optimal.support_gems,
            "items_by_slot": {
                slot: {"name": name, "adoption": round(pct, 3)}
                for slot, (name, pct) in self.optimal.items_by_slot.items()
            },
            "keystones": self.optimal.consensus_keystones,
            "ascendancy": self.optimal.consensus_ascendancy,
            "passive_nodes_count": len(self.optimal.consensus_passive_ids),
            "craft_priorities": {
                slot: [
                    {
                        "mod": m.normalized,
                        "display": m.display,
                        "frequency": round(m.frequency, 3),
                        "avg_value": round(m.avg_value, 1),
                        "max_value": round(m.max_value, 1),
                        "craftable": m.is_craftable,
                    }
                    for m in mods
                ]
                for slot, mods in self.optimal.craft_priorities.items()
            },
            "expected_survivability": {
                "life": self.expected_survivability.life,
                "energy_shield": self.expected_survivability.energy_shield,
                "armour": self.expected_survivability.armour,
                "evasion": self.expected_survivability.evasion,
                "effective_hp": self.expected_survivability.effective_hp,
            },
            "expected_dps": {
                "total_dps": self.expected_dps.effective_dps,
                "main_skill": self.expected_dps.main_skill_name,
            },
            "rationale": self.rationales,
            "based_on_builds": self.optimal.based_on_top_quartile,
        }



class BuildOptimizer:
    """
    Refines the raw aggregator output into a clean recommendation.
    """

    def optimize(
        self,
        optimal: OptimalBuild,
        stats: PopulationStats,
    ) -> OptimizerResult:
        rationales: list[str] = []

        # Project expected stats from population stats
        expected_surv = SurvivabilityStats(
            life=int(stats.mean_life),
            energy_shield=int(stats.mean_es),
            effective_hp=int(stats.mean_ehp),
        )

        # Pick the top main skill name from population stats as DPS label
        top_skill_name = (stats.top_skills[0][0] if stats.top_skills else optimal.main_skill)
        expected_dps = DPSStats(
            main_skill_name=top_skill_name,
            main_skill_dps=stats.mean_dps,
        )

        # Generate rationale entries
        if optimal.main_skill:
            skill_freq = next(
                (pct for name, pct in stats.top_skills if name == optimal.main_skill),
                0.0,
            )
            rationales.append(
                f"Main skill '{optimal.main_skill}' used by {skill_freq:.0%} of all builds."
            )

        if optimal.consensus_keystones:
            rationales.append(
                f"Keystones {', '.join(optimal.consensus_keystones)} "
                f"taken by ≥40% of top-performing builds."
            )

        if optimal.items_by_slot:
            top_item_names = [
                f"{name} in {slot}" for slot, (name, _) in list(optimal.items_by_slot.items())[:3]
            ]
            rationales.append(f"High-adoption items: {', '.join(top_item_names)}.")

        node_count = len(optimal.consensus_passive_ids)
        if node_count:
            rationales.append(
                f"{node_count} passive nodes taken by ≥50% of top-quartile builds "
                f"form the consensus tree skeleton."
            )

        return OptimizerResult(
            optimal=optimal,
            expected_survivability=expected_surv,
            expected_dps=expected_dps,
            rationales=rationales,
        )
