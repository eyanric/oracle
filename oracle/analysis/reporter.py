"""
Report generator for ORACLE.

Produces output in three formats:
  - Rich terminal leaderboard (default)
  - JSON (--output json)
  - CSV (--output csv)
"""
from __future__ import annotations

import csv
import json
import math
import sys
from io import StringIO
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich import box

from oracle.analysis.aggregator import ModFrequency, OptimalBuild, PopulationStats
from oracle.analysis.optimizer import OptimizerResult
from oracle.models.build import Build

console = Console()


def render_leaderboard(
    builds: list[Build],
    *,
    top_n: int = 20,
    output_file: Path | None = None,
) -> None:
    """Print a Rich table of the top N builds by composite score."""
    ranked = sorted(
        (b for b in builds if b.score),
        key=lambda b: b.score.total,  # type: ignore[union-attr]
        reverse=True,
    )[:top_n]

    table = Table(
        title=f"ORACLE — Top {len(ranked)} Builds",
        box=box.HEAVY_HEAD,
        show_lines=True,
    )
    table.add_column("#", justify="right", style="dim")
    table.add_column("Character", style="bold")
    table.add_column("Account")
    table.add_column("Lvl", justify="right")
    table.add_column("Score", justify="right", style="yellow bold")
    table.add_column("Surv", justify="right")
    table.add_column("DPS", justify="right")
    table.add_column("Speed", justify="right")
    table.add_column("Consist", justify="right")
    table.add_column("Main Skill")
    table.add_column("EHP", justify="right")

    for i, b in enumerate(ranked, 1):
        s = b.score
        sk = b.dps_stats.main_skill_name[:20] if b.dps_stats else ""
        ehp_str = f"{b.surv_stats.effective_hp / 1000:.0f}k" if b.surv_stats and b.surv_stats.effective_hp else "—"
        table.add_row(
            str(i),
            b.entry.character_name,
            b.entry.account_name,
            str(b.entry.level),
            f"{s.total:.3f}",        # type: ignore[union-attr]
            f"{s.survivability:.2f}",  # type: ignore[union-attr]
            f"{s.dps:.2f}",            # type: ignore[union-attr]
            f"{s.speed:.2f}",          # type: ignore[union-attr]
            f"{s.consistency:.2f}",    # type: ignore[union-attr]
            sk,
            ehp_str,
        )

    target_console = Console(file=open(output_file, "w", encoding="utf-8")) if output_file else console  # noqa: WPS515
    target_console.print(table)
    if output_file:
        console.print(f"[green]Leaderboard written to {output_file}[/green]")


def render_optimal(result: OptimizerResult) -> None:
    """Print the optimal build recommendation to the terminal."""
    console.rule("[bold yellow]ORACLE Optimal Build Recommendation[/bold yellow]")
    console.print(result.optimal.summary())
    console.print()

    # Expected stats panel
    table = Table(title="Expected Stats (top-quartile median)", box=box.SIMPLE)
    table.add_column("Stat")
    table.add_column("Value", justify="right")

    surv = result.expected_survivability
    dps = result.expected_dps

    rows = [
        ("Effective HP", f"{surv.effective_hp / 1000:.1f}k" if surv.effective_hp else "—"),
        ("Energy Shield", f"{surv.energy_shield:,}"),
        ("Main Skill DPS", f"{dps.effective_dps / 1_000_000:.2f}M" if dps.effective_dps else "—"),
    ]
    for stat_name, value in rows:
        table.add_row(stat_name, value)
    console.print(table)

    if result.rationales:
        console.rule("[dim]Rationale[/dim]")
        for r in result.rationales:
            console.print(f"  • {r}")


def render_population_stats(stats: PopulationStats) -> None:
    """Print population statistics to the terminal."""
    console.rule("[bold]Population Statistics[/bold]")
    table = Table(box=box.SIMPLE, show_header=False)
    table.add_column("Metric")
    table.add_column("Value", justify="right")

    table.add_row("Builds analyzed", str(stats.count))
    table.add_row("Mean Life", f"{stats.mean_life:,.0f}")
    table.add_row("Median Life", f"{stats.median_life:,.0f}")
    table.add_row("Mean ES", f"{stats.mean_es:,.0f}")
    table.add_row("Mean EHP", f"{stats.mean_ehp / 1000:.1f}k" if stats.mean_ehp else "—")
    table.add_row("Mean DPS", f"{stats.mean_dps / 1_000_000:.2f}M" if stats.mean_dps else "—")
    table.add_row("Median DPS", f"{stats.median_dps / 1_000_000:.2f}M" if stats.median_dps else "—")
    table.add_row("MCP coverage", f"{stats.mcp_coverage:.1%}")
    table.add_row(
        "Mean tree efficiency",
        f"{stats.mean_tree_efficiency:.1%}" if stats.mean_tree_efficiency else "—",
    )
    console.print(table)

    if stats.top_skills:
        console.print("\n[bold]Top Skills[/bold]")
        for name, pct in stats.top_skills[:10]:
            bar = "█" * int(pct * 20) + "░" * (20 - int(pct * 20))
            console.print(f"  {name:<30} {bar} {pct:.1%}")

    if stats.top_ascendancy_nodes:
        console.print("\n[bold]Top Ascendancy Nodes[/bold]")
        for name, pct in stats.top_ascendancy_nodes[:10]:
            console.print(f"  {name:<40} {pct:.1%}")

    if stats.top_flask_types:
        console.print("\n[bold]Top Flask Types[/bold]")
        for name, pct in stats.top_flask_types[:10]:
            bar = "█" * int(pct * 20) + "░" * (20 - int(pct * 20))
            console.print(f"  {name:<30} {bar} {pct:.1%}")

    if stats.top_rare_bases_by_slot:
        console.print("\n[bold]Top Rare Bases by Slot (top-quartile)[/bold]")
        for slot, bases in sorted(stats.top_rare_bases_by_slot.items()):
            console.print(f"  [dim]{slot}[/dim]")
            for base, pct in bases[:3]:
                console.print(f"    {base:<35} {pct:.1%}")

    if stats.top_keystones:
        console.print("\n[bold]Top Keystones (top-quartile)[/bold]")
        for name, pct in stats.top_keystones[:10]:
            bar = "\u2588" * int(pct * 20) + "\u2591" * (20 - int(pct * 20))
            console.print(f"  {name:<35} {bar} {pct:.1%}")

    if stats.mean_validation_score > 0:
        score_color = (
            "green" if stats.mean_validation_score >= 7
            else "yellow" if stats.mean_validation_score >= 4
            else "red"
        )
        console.print(
            f"\n[bold]Build Health (pob-mcp)[/bold]  "
            f"[{score_color}]Mean score: {stats.mean_validation_score:.1f}/10[/{score_color}]"
        )

    if stats.top_mods_by_slot:
        console.print("\n[bold]Top Mods by Slot — Craft Priority (top-quartile)[/bold]")
        for slot, mods in sorted(stats.top_mods_by_slot.items()):
            if not mods:
                continue
            console.print(f"  [dim]{slot}[/dim]")
            for m in mods[:8]:
                craft_tag = " [yellow][CRAFT][/yellow]" if m.is_craftable else ""
                avg_str = f"  avg={m.avg_value:.0f}" if m.avg_value else ""
                console.print(
                    f"    {m.display[:50]:<52} {m.frequency:.1%}{avg_str}{craft_tag}"
                )


# ── JSON / CSV export ─────────────────────────────────────────────────────────

def _sanitize(obj: object) -> object:
    """Recursively replace NaN/Inf floats with None so JSON remains valid."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_sanitize(v) for v in obj)
    return obj


def export_json(
    builds: list[Build],
    result: OptimizerResult,
    stats: PopulationStats,
    output_path: Path,
) -> None:
    payload = {
        "optimal": result.to_dict(),
        "population": {
            "count": stats.count,
            "mean_life": stats.mean_life,
            "median_life": stats.median_life,
            "mean_es": stats.mean_es,
            "mean_ehp": stats.mean_ehp,
            "mean_dps": stats.mean_dps,
            "median_dps": stats.median_dps,
            "top_skills": stats.top_skills,
            "top_ascendancy_nodes": stats.top_ascendancy_nodes,
            "top_items_by_slot": stats.top_items_by_slot,
            "top_flask_types": stats.top_flask_types,
            "top_unique_item_mods_by_slot": {
                slot: [
                    {
                        "item_name": entry.item_name,
                        "adoption": round(entry.adoption, 3),
                        "mods": [
                            {
                                "mod": m.normalized,
                                "display": m.display,
                                "frequency": round(m.frequency, 3),
                                "avg_value": round(m.avg_value, 1),
                                "max_value": round(m.max_value, 1),
                                "craftable": m.is_craftable,
                            }
                            for m in entry.mods
                        ],
                    }
                    for entry in entries
                ]
                for slot, entries in stats.top_unique_item_mods_by_slot.items()
            },
            "top_rare_bases_by_slot": stats.top_rare_bases_by_slot,
            "top_mods_by_slot": {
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
                for slot, mods in stats.top_mods_by_slot.items()
            },
            "node_heatmap": {str(k): v for k, v in stats.node_frequencies.items()},
            "top_keystones": stats.top_keystones,
            "mean_validation_score": stats.mean_validation_score,
            "mean_tree_efficiency": stats.mean_tree_efficiency,
            "median_tree_efficiency": stats.median_tree_efficiency,
            "mcp_coverage": stats.mcp_coverage,
        },
        "leaderboard": [_build_to_dict(b) for b in sorted(
            (b for b in builds if b.score),
            key=lambda b: b.score.total,  # type: ignore[union-attr]
            reverse=True,
        )],
    }
    output_path.write_text(json.dumps(_sanitize(payload), indent=2), encoding="utf-8")
    console.print(f"[green]JSON report written to {output_path}[/green]")


def export_csv(builds: list[Build], output_path: Path) -> None:
    ranked = sorted(
        (b for b in builds if b.score),
        key=lambda b: b.score.total,  # type: ignore[union-attr]
        reverse=True,
    )
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "rank", "character", "account", "level",
            "score_total", "score_survivability", "score_dps",
            "score_speed", "score_consistency",
            "main_skill", "life", "es", "ehp", "dps",
        ])
        for i, b in enumerate(ranked, 1):
            s = b.score
            surv = b.surv_stats
            dps_s = b.dps_stats
            writer.writerow([
                i,
                b.entry.character_name,
                b.entry.account_name,
                b.entry.level,
                round(s.total, 4) if s else "",               # type: ignore[union-attr]
                round(s.survivability, 4) if s else "",        # type: ignore[union-attr]
                round(s.dps, 4) if s else "",                  # type: ignore[union-attr]
                round(s.speed, 4) if s else "",                # type: ignore[union-attr]
                round(s.consistency, 4) if s else "",          # type: ignore[union-attr]
                dps_s.main_skill_name if dps_s else "",
                surv.life if surv else "",
                surv.energy_shield if surv else "",
                int(surv.effective_hp) if surv and surv.effective_hp else "",
                int(dps_s.effective_dps) if dps_s else "",
            ])
    console.print(f"[green]CSV report written to {output_path}[/green]")


# ── Internal helpers ──────────────────────────────────────────────────────────

def _build_to_dict(b: Build) -> dict:
    s = b.score
    surv = b.surv_stats
    dps_s = b.dps_stats
    econ = b.econ_stats
    return {
        "character": b.entry.character_name,
        "account": b.entry.account_name,
        "class": b.entry.character_class,
        "level": b.entry.level,
        "rank": b.entry.rank,
        "score": {
            "total": round(s.total, 4) if s else None,
            "survivability": round(s.survivability, 4) if s else None,
            "dps": round(s.dps, 4) if s else None,
            "speed": round(s.speed, 4) if s else None,
            "consistency": round(s.consistency, 4) if s else None,
        },
        "main_skill": dps_s.main_skill_name if dps_s else None,
        "ninja_url": b.entry.ninja_url or None,
        "keystones": b.keystones,
        "mcp_enriched": b.mcp_enriched,
        "tree_efficiency": round(b.tree_efficiency, 4) if b.tree_efficiency else None,
        "validation_score": b.validation_score if b.validation_score > 0 else None,
        "validation_issues": b.validation_issues,
        "validation_warnings": b.validation_warnings,
        "mcp_quality": round(s.mcp_quality, 4) if s and s.mcp_quality else None,
        "life": surv.life if surv else None,
        "energy_shield": surv.energy_shield if surv else None,
        "effective_hp": int(surv.effective_hp) if surv and surv.effective_hp else None,
        "dps": int(dps_s.effective_dps) if dps_s else None,
    }
