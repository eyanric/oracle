"""
pob-mcp integration layer: enriches ORACLE Build objects using a pool of
concurrent pob-mcp Node.js processes.

Each build with a `pob_xml` payload is analysed by pob-mcp's `analyze_build`
tool, which returns numerical stats *and* structural data (keystones,
validation, tree info) in a single call.  The results are applied to the
Build in-place, overriding the baseline stats set by PoBParser.

Pool size defaults to 4 concurrent Node processes.  For 100 builds this
gives roughly a 4× throughput improvement over a single process.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from oracle.parsers.pob_mcp_client import MCPBuildData, MCPError, PoBMCPClientPool
from oracle.models.metrics import SurvivabilityStats, DPSStats, SpeedStats

if TYPE_CHECKING:
    from oracle.models.build import Build

log = logging.getLogger(__name__)

# Number of concurrent pob-mcp Node.js processes
_DEFAULT_POOL_SIZE = 4


async def enrich_builds_with_mcp(
    builds: list["Build"],
    pool_size: int = _DEFAULT_POOL_SIZE,
) -> int:
    """
    Enrich all builds that have ``pob_xml`` with pob-mcp full analysis.

    Starts *pool_size* concurrent Node.js pob-mcp processes and distributes
    builds across them for parallel processing.  Each successfully enriched
    build receives:

    - Numerical stats (life, ES, DPS, resistances, armour, etc.)
    - Keystone names from passive tree analysis
    - Ascendancy node names
    - Build validation score and critical issue / warning titles
    - Tree pathing efficiency rating
    - Main skill and support gem names (overrides PoBParser guess when found)

    Returns the count of successfully enriched builds.
    Logs explicit warnings when enrichment fails for part or all of the batch.
    """
    targets = [b for b in builds if b.pob_xml]
    if not targets:
        return 0

    try:
        async with PoBMCPClientPool(size=pool_size) as pool:
            async def _process(build: "Build") -> bool:
                for attempt in (1, 2):
                    try:
                        async with pool.acquire() as client:
                            data = await client.get_full_analysis(
                                build.pob_xml, build.character_name
                            )
                        _apply_mcp_data(build, data)
                        return True
                    except MCPError as exc:
                        if attempt == 2:
                            log.warning("pob-mcp skipped %s: %s", build.character_name, exc)
                            return False
                    except Exception as exc:
                        if attempt == 2:
                            log.warning("pob-mcp error for %s: %s", build.character_name, exc)
                            return False
                return False

            total = len(targets)
            tasks = [asyncio.create_task(_process(b)) for b in targets]
            enriched = 0
            for index, task in enumerate(asyncio.as_completed(tasks), start=1):
                if await task:
                    enriched += 1
                if index % 10 == 0 or index == total:
                    log.info(
                        "pob-mcp progress: %d/%d processed (%d enriched)",
                        index,
                        total,
                        enriched,
                    )
            if enriched < len(targets):
                log.warning("pob-mcp enriched %d/%d builds", enriched, len(targets))
            else:
                log.info("pob-mcp enriched %d/%d builds", enriched, len(targets))
            return enriched

    except MCPError as exc:
        log.warning("pob-mcp pool failed, retaining PoBParser baseline: %s", exc)
        return 0
    except Exception as exc:
        log.warning("pob-mcp unexpected error, retaining PoBParser baseline: %s", exc)
        return 0


def _apply_mcp_data(build: "Build", data: MCPBuildData) -> None:
    """Apply all fields from MCPBuildData to a Build object in-place."""
    # ── Numerical stats → model objects ──────────────────────────────────────
    stats = data.get("stats", {})
    if stats:
        skill_name = (
            data.get("main_skill")
            or (build.dps_stats.main_skill_name if build.dps_stats else "")
        )
        build.surv_stats = _stats_to_survivability(stats)
        build.dps_stats = _stats_to_dps(stats, skill_name)
        build.speed_stats = _stats_to_speed(stats)

    # ── Structural / analysis data ────────────────────────────────────────────
    build.keystones = data.get("keystones", [])
    build.tree_efficiency = data.get("tree_efficiency", 0.0)
    build.validation_score = data.get("validation_score", 0.0)
    build.validation_issues = data.get("validation_issues", [])
    build.validation_warnings = data.get("validation_warnings", [])
    build.mcp_enriched = True

    # Override main skill name when pob-mcp gave us one and we have dps_stats
    if data.get("main_skill") and build.dps_stats:
        build.dps_stats.main_skill_name = data["main_skill"]


# ── Stat → model converters ───────────────────────────────────────────────────

def _get(stats: dict[str, float], *names: str, default: float = 0.0) -> float:
    """Return the value of the first key found in stats."""
    for name in names:
        if name in stats:
            return stats[name]
    return default


def _stats_to_survivability(stats: dict[str, float]) -> SurvivabilityStats:
    life = int(_get(stats, "Life", "TotalLife"))
    es = int(_get(stats, "EnergyShield", "TotalEnergyShield"))
    armour = int(_get(stats, "Armour", "TotalArmour"))
    evasion = int(_get(stats, "Evasion", "TotalEvasion"))
    ward = int(_get(stats, "Ward", "TotalWard"))
    fire_res = int(_get(stats, "FireResist", "FireResistance"))
    cold_res = int(_get(stats, "ColdResist", "ColdResistance"))
    lightning_res = int(_get(stats, "LightningResist", "LightningResistance"))
    chaos_res = int(_get(stats, "ChaosResist", "ChaosResistance"))
    block = int(_get(stats, "BlockChance", "AttackBlockChance"))
    suppress = int(_get(stats, "SpellSuppressionChance", "SpellSuppression"))
    endurance = int(_get(stats, "EnduranceChargesMax", "MaxEnduranceCharges"))

    surv = SurvivabilityStats(
        life=life,
        energy_shield=es,
        armour=armour,
        evasion=evasion,
        ward=ward,
        fire_res=min(fire_res, 90),
        cold_res=min(cold_res, 90),
        lightning_res=min(lightning_res, 90),
        chaos_res=min(chaos_res, 90),
        block_chance=min(block, 100),
        spell_suppress=min(suppress, 100),
        endurance_charges_max=endurance,
    )
    # Prefer pob-mcp's pre-calculated EHP if available
    ehp = _get(stats, "TotalEHP", "EffectiveHitPool")
    surv.effective_hp = ehp if ehp > 0 else surv.compute_effective_hp()
    return surv


def _stats_to_dps(stats: dict[str, float], skill_name: str = "") -> DPSStats:
    main_dps = _get(stats, "SkillDPS", "TotalDPS", "CombinedDPS", "MinionTotalDPS")
    return DPSStats(
        main_skill_dps=main_dps,
        main_skill_name=skill_name,
        ignite_dps=_get(stats, "IgniteDPS", "IgniteDoTDPS"),
        bleed_dps=_get(stats, "BleedDPS", "BleedDoTDPS"),
        poison_dps=_get(stats, "PoisonDPS", "PoisonDoTDPS"),
        hits_per_second=_get(stats, "HitsPerSecond", "CastSpeed", "AttackSpeed"),
    )


def _stats_to_speed(stats: dict[str, float]) -> SpeedStats:
    ms = _get(stats, "MovementSpeed", "MovementSpeedMod", "IncreasedMovementSpeed")
    cast = _get(stats, "CastSpeed", "CastsPerSecond")
    attack = _get(stats, "AttackSpeed", "AttacksPerSecond")
    return SpeedStats(
        movement_speed_pct=ms,
        cast_speed=cast,
        attack_speed=attack,
    )


# ── Public re-exports for backwards compatibility ─────────────────────────────

# These names were exported from the old module; keep them available.
stats_to_survivability = _stats_to_survivability
stats_to_dps = _stats_to_dps
stats_to_speed = _stats_to_speed

# Old batch function name still works
batch_enrich_with_pob_mcp = enrich_builds_with_mcp
