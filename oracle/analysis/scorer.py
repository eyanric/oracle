"""Build scorer for ORACLE.

Computes 0.0–1.0 scores for each metric dimension and a weighted composite.
Metrics are normalized against the population of analyzed builds (min-max scaling).

Scoring dimensions:
  survivability  — effective HP, max resistances, block/suppress
  dps            — effective DPS (may be DoT or hit-based)
  speed          — movement speed + blink availability
  consistency    — measured at the aggregator level, set here per-build
"""
from __future__ import annotations

import logging
import math
from statistics import mean, stdev
from typing import Optional, Sequence

from oracle.config import MetricWeights
from oracle.models.build import Build
from oracle.models.metrics import (
    BuildScore,
    DPSStats,
    SpeedStats,
    SurvivabilityStats,
)

log = logging.getLogger(__name__)


# ── Thresholds used for normalisation ────────────────────────────────────────
# These represent "excellent" values — builds matching or exceeding these get 1.0

_SURV_EHP_EXCELLENT = 100_000    # 100k EHP is top-tier
_SURV_RES_EXCELLENT = 300        # sum of fire+cold+lightning at cap (75 * 4)
_DPS_EXCELLENT = 50_000_000      # 50M DPS is mirror-tier
_SPEED_MS_EXCELLENT = 60         # 60% increased movement speed


class BuildScorer:
    """
    Scores a list of builds on normalised 0-1 scale for each metric,
    then combines them with the configured weights.
    """

    def __init__(self, weights: MetricWeights) -> None:
        self._weights = weights

    def score_all(self, builds: list[Build]) -> list[Build]:
        """
        Score all builds in-place and return them sorted by total score (desc).
        Normalises metrics across the population for fair comparison.
        """
        # First pass: compute raw metric values
        for build in builds:
            build.score = self._init_score(build)

        # Second pass: normalise and weight
        self._normalise_and_weight(builds)

        builds.sort(key=lambda b: b.score.total if b.score else 0.0, reverse=True)
        return builds

    def score_single(self, build: Build) -> BuildScore:
        """Score a single build using absolute thresholds (not population-relative)."""
        score = self._init_score(build)
        score.survivability = self._score_survivability_abs(build.surv_stats)
        score.dps = self._score_dps_abs(build.dps_stats)
        score.speed = self._score_speed_abs(build.speed_stats)
        score.total = self._weighted_total(score)
        return score

    # ── Internal ──────────────────────────────────────────────────────────────

    def _init_score(self, build: Build) -> BuildScore:
        return BuildScore(
            character_name=build.character_name,
            account_name=build.account_name,
            rank=build.entry.rank,
            surv_stats=build.surv_stats,
            dps_stats=build.dps_stats,
            speed_stats=build.speed_stats,
            econ_stats=build.econ_stats,
            pob_available=build.has_pob,
        )

    def _normalise_and_weight(self, builds: list[Build]) -> None:
        """Normalise across the population then compute weighted totals."""
        surv_values = [b.surv_stats.effective_hp if b.surv_stats else 0.0 for b in builds]
        dps_values = [b.dps_stats.effective_dps if b.dps_stats else 0.0 for b in builds]
        speed_values = [
            b.speed_stats.movement_speed_pct if b.speed_stats else 0.0 for b in builds
        ]
        tree_values = [b.tree_efficiency if b.tree_efficiency > 0 else 0.0 for b in builds]
        validation_values = [
            (b.validation_score / 10.0) if b.validation_score > 0 else 0.0 for b in builds
        ]

        def minmax_norm(value: float, values: list[float], invert: bool = False) -> float:
            vmin = min(values) if values else 0.0
            vmax = max(values) if values else 1.0
            if vmax == vmin:
                return 0.5
            score = (value - vmin) / (vmax - vmin)
            return 1.0 - score if invert else score

        for i, build in enumerate(builds):
            if not build.score:
                continue
            surv_score = minmax_norm(surv_values[i], surv_values)
            dps_score = minmax_norm(dps_values[i], dps_values)
            speed_score = minmax_norm(speed_values[i], speed_values)

            tree_score = minmax_norm(tree_values[i], tree_values)
            validation_score = minmax_norm(validation_values[i], validation_values)
            if build.mcp_enriched:
                build.score.mcp_quality = 0.60 * validation_score + 0.40 * tree_score
                surv_score = 0.85 * surv_score + 0.15 * build.score.mcp_quality
                dps_score = 0.85 * dps_score + 0.15 * build.score.mcp_quality
                speed_score = 0.90 * speed_score + 0.10 * tree_score

            build.score.survivability = surv_score
            build.score.dps = dps_score
            build.score.speed = speed_score
            # consistency is set separately by the aggregator
            build.score.total = self._weighted_total(build.score)

    def _weighted_total(self, score: BuildScore) -> float:
        w = self._weights
        return (
            score.survivability * w.survivability
            + score.dps * w.dps
            + score.speed * w.speed
            + score.consistency * w.consistency
        )

    # ── Absolute scorers (for single-build context) ───────────────────────────

    @staticmethod
    def _score_survivability_abs(stats: Optional[SurvivabilityStats]) -> float:
        if stats is None:
            return 0.0
        ehp_score = min(stats.effective_hp / _SURV_EHP_EXCELLENT, 1.0)
        res_score = min(stats.max_res_sum / _SURV_RES_EXCELLENT, 1.0)
        block_score = min(stats.block_chance / 100.0, 1.0) * 0.5
        suppress_score = min(stats.spell_suppress / 100.0, 1.0) * 0.5
        return (ehp_score * 0.6 + res_score * 0.3 + (block_score + suppress_score) * 0.1)

    @staticmethod
    def _score_dps_abs(stats: Optional[DPSStats]) -> float:
        if stats is None:
            return 0.0
        dps = stats.effective_dps
        if dps <= 0:
            return 0.0
        # Log-scale: ln(dps+1) / ln(max+1)
        return min(math.log1p(dps) / math.log1p(_DPS_EXCELLENT), 1.0)

    @staticmethod
    def _score_speed_abs(stats: Optional[SpeedStats]) -> float:
        if stats is None:
            return 0.0
        ms_score = min(stats.movement_speed_pct / _SPEED_MS_EXCELLENT, 1.0)
        blink_bonus = 0.2 if stats.has_movement_skill else 0.0
        return min(ms_score * 0.8 + blink_bonus, 1.0)
