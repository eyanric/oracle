"""
ORACLE — Optimal Ranking Algorithm for Character and League Evaluation.

Usage examples:

  oracle analyze --league Mirage --class Chieftain --skill "Righteous Fire"
  oracle analyze --league Mirage --class Chieftain --skill "Righteous Fire" --output json
  oracle report --input results/rf_chieftain.json
  oracle cache clear
  oracle cache stats
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Iterable

import click
from rich.console import Console
from rich.logging import RichHandler

from oracle.analysis.aggregator import BuildAggregator
from oracle.analysis.optimizer import BuildOptimizer
from oracle.analysis.reporter import (
    export_csv,
    export_json,
    render_leaderboard,
    render_optimal,
    render_population_stats,
)
from oracle.analysis.scorer import BuildScorer
from oracle.collectors.poe_economy import PoeNinjaEconomy
from oracle.collectors.poeninja import PoeNinjaScraper
from oracle.collectors.pobninja import PoBFetcher
from oracle.config import OracleConfig, FilterConfig, load_config
from oracle.db.cache import Cache
from oracle.models.build import Build, BuildEntry
from oracle.parsers.pob_xml import PoBParser, decode_pob_code

# Force UTF-8 stdout/stderr so Rich can write non-ASCII character names on Windows.
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')  # type: ignore[attr-defined]
    except Exception:
        pass

console = Console(highlight=False, emoji=False)
BUILD_CAP = 100
FILTERED_FETCH_MULTIPLIER = 5

logging.basicConfig(
    level=logging.WARNING,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
log = logging.getLogger("oracle")


def _fmt_seconds(seconds: float) -> str:
    return f"{seconds:.1f}s"


def _requires_extended_candidate_pool(filters: FilterConfig) -> bool:
    return bool(
        filters.support_gems
        or filters.items
        or filters.passives
        or filters.atlas
        or filters.bandit
        or filters.pantheon_major
        or filters.pantheon_minor
        or filters.search
    )


def _build_filter_summary(cfg: OracleConfig) -> str:
    f = cfg.filters
    return (
        f"league={cfg.league}, class={f.character_class or 'any'}, "
        f"skills={len(f.skills)}, supports={len(f.support_gems)}, items={len(f.items)}, "
        f"passives={len(f.passives)}, atlas={len(f.atlas)}, mcp={'on' if cfg.mcp.enabled else 'off'}"
    )


@click.group()
@click.option("--config", "-c", "config_path", default="oracle_config.toml", show_default=True, help="Path to config file.")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging.")
@click.pass_context
def main(ctx: click.Context, config_path: str, verbose: bool) -> None:
    """ORACLE — PoE Build Analysis Engine."""
    if verbose:
        logging.getLogger("oracle").setLevel(logging.DEBUG)
    ctx.ensure_object(dict)
    cfg = load_config(Path(config_path))
    ctx.obj["config"] = cfg


@main.command()
@click.option("--league", "-l", default=None, help="League name (e.g. Mirage).")
@click.option("--class", "char_class", "-k", default=None, help="Character class (e.g. Chieftain).")
@click.option("--skill", "-s", "skills", multiple=True, help="Skill name(s) to filter on. Repeatable.")
@click.option("--support", "-u", "support_gems", multiple=True, help="Support gem(s) to filter on. Repeatable.")
@click.option("--item", "-i", "items", multiple=True, help="Item name(s) to filter on. Repeatable.")
@click.option("--passive", "-p", "passives", multiple=True, help="Passive node(s) to filter on. Repeatable.")
@click.option("--atlas", "-a", "atlas", multiple=True, help="Atlas node(s) to filter on. Repeatable.")
@click.option("--bandit", default=None, help="Bandit choice filter (Alira, Oak, Kleptomania, None).")
@click.option("--pantheon-major", default=None, help="Pantheon major deity filter.")
@click.option("--pantheon-minor", default=None, help="Pantheon minor deity filter.")
@click.option("--search", default=None, help="Raw poe.ninja search string.")
@click.option("--output", "-o", "output_format", default="terminal", type=click.Choice(["terminal", "json", "csv"]), show_default=True)
@click.option("--out-file", "-f", "out_file", default=None, help="Output file path (defaults to results/<slug>.<format>).")
@click.option("--no-cache", is_flag=True, help="Bypass cache and fetch fresh data.")
@click.pass_context
def analyze(
    ctx: click.Context,
    league: str | None,
    char_class: str | None,
    skills: tuple[str, ...],
    support_gems: tuple[str, ...],
    items: tuple[str, ...],
    passives: tuple[str, ...],
    atlas: tuple[str, ...],
    bandit: str | None,
    pantheon_major: str | None,
    pantheon_minor: str | None,
    search: str | None,
    output_format: str,
    out_file: str | None,
    no_cache: bool,
) -> None:
    """Collect, score, and rank builds based on filter criteria."""
    cfg: OracleConfig = ctx.obj["config"]

    # CLI flags override config
    if league:
        cfg.league = league
    if char_class:
        cfg.filters.character_class = char_class
    if skills:
        cfg.filters.skills = list(skills)
    # Build collection is capped at 100 by poe.ninja first-page results.
    if support_gems:
        cfg.filters.support_gems = list(support_gems)
    if items:
        cfg.filters.items = list(items)
    if passives:
        cfg.filters.passives = list(passives)
    if atlas:
        cfg.filters.atlas = list(atlas)
    if bandit is not None:
        cfg.filters.bandit = bandit
    if pantheon_major is not None:
        cfg.filters.pantheon_major = pantheon_major
    if pantheon_minor is not None:
        cfg.filters.pantheon_minor = pantheon_minor
    if search is not None:
        cfg.filters.search = search

    asyncio.run(_run_analyze(cfg, output_format, out_file, no_cache))


@main.command()
@click.option("--league", "-l", default=None, help="League name (e.g. Mirage).")
@click.option("--no-cache", is_flag=True, help="Bypass cache and fetch fresh data.")
@click.pass_context
def filters(ctx: click.Context, league: str | None, no_cache: bool) -> None:
    """Fetch filter metadata and output JSON."""
    cfg: OracleConfig = ctx.obj["config"]
    if league:
        cfg.league = league
    asyncio.run(_run_filters(cfg, no_cache))


async def _run_filters(cfg: OracleConfig, no_cache: bool) -> None:
    cache = Cache(cfg.cache_path, default_ttl=cfg.cache_ttl)
    await cache.connect()
    if no_cache:
        await cache.purge_expired(force=True)

    try:
        econ = PoeNinjaEconomy()
        items = await econ.fetch_unique_item_names(cfg.league, cache)
        print(json.dumps({"items": items}, ensure_ascii=False))
    finally:
        await cache.close()


async def _run_analyze(
    cfg: OracleConfig,
    output_format: str,
    out_file: str | None,
    no_cache: bool,
) -> None:
    run_started = time.perf_counter()
    cache = Cache(cfg.cache_path, default_ttl=cfg.cache_ttl)
    await cache.connect()
    if no_cache:
        await cache.purge_expired(force=True)

    builds: list[Build] = []
    target_limit = BUILD_CAP
    collect_limit = target_limit * FILTERED_FETCH_MULTIPLIER if _requires_extended_candidate_pool(cfg.filters) else target_limit

    try:
        console.print(f"[cyan]Run config: {_build_filter_summary(cfg)}[/cyan]")
        if collect_limit > target_limit:
            console.print(
                f"[cyan]Advanced filters enabled: collecting up to {collect_limit} candidates "
                f"to preserve up to {target_limit} fully filtered builds.[/cyan]"
            )

        collect_started = time.perf_counter()
        console.print("[yellow]Collecting builds from poe.ninja…[/yellow]")
        builds = await _collect_from_poeninja(cfg, cache, collect_limit)
        print(f"PROGRESS:collect:{len(builds)}/{collect_limit}", flush=True)

        if not builds:
            console.print("[yellow]No builds collected. Proceeding with empty result set.[/yellow]")

        console.print(
            f"[green]Collected {len(builds)} builds in {_fmt_seconds(time.perf_counter() - collect_started)}.[/green]"
        )

        # Resolve PoB links from character pages when row data does not include it.
        resolve_started = time.perf_counter()
        console.print("[yellow]Resolving PoB exports from poe.ninja character pages…[/yellow]")
        resolved = await _resolve_pob_data_from_ninja(builds, cfg, cache)
        console.print(
            f"[green]Resolved PoB exports for {resolved}/{len(builds)} builds "
            f"in {_fmt_seconds(time.perf_counter() - resolve_started)}.[/green]"
        )

        pob_targets = [b for b in builds if b.entry.pob_code or b.entry.pob_url]
        if pob_targets:
            enrich_started = time.perf_counter()
            console.print(f"[yellow]Fetching PoB data for {len(pob_targets)} builds…[/yellow]")
            await _enrich_with_pob(pob_targets, cfg, cache)
            console.print(
                f"[green]PoB enrichment completed in {_fmt_seconds(time.perf_counter() - enrich_started)}.[/green]"
            )

        enriched = sum(1 for b in builds if b.items)
        console.print(f"[green]Enriched {enriched}/{len(builds)} builds with item data.[/green]")
        print(f"PROGRESS:pob:{enriched}/{len(builds)}", flush=True)

        if builds and cfg.mcp.enabled and cfg.mcp.require_for_scoring:
            mcp_builds = [b for b in builds if b.mcp_enriched]
            if mcp_builds:
                console.print(
                    f"[cyan]Using pob-mcp-enriched builds for scoring: {len(mcp_builds)}/{len(builds)}[/cyan]"
                )
                builds = mcp_builds
            else:
                console.print(
                    "[red]No builds were enriched by pob-mcp; cannot score with MCP-only mode.[/red]"
                )
                console.print(
                    "[red]Fix: install pob-mcp dependencies and build it: "
                    "cd pob-mcp && npm install && npm run build[/red]"
                )
                sys.exit(1)

        # Enforce all selected filters locally so long filter lists are never
        # silently truncated by upstream query-string parsing.
        local_filter_started = time.perf_counter()
        before_filter = len(builds)
        builds = _apply_local_filters(builds, cfg.filters)
        if len(builds) != before_filter:
            console.print(
                f"[cyan]Applied local filters: {before_filter} -> {len(builds)} builds "
                f"in {_fmt_seconds(time.perf_counter() - local_filter_started)}.[/cyan]"
            )

        if not builds:
            console.print("[yellow]No builds remain after applying filters. Producing empty result set.[/yellow]")

        if len(builds) > target_limit:
            before_trim = len(builds)
            builds = builds[:target_limit]
            console.print(
                f"[cyan]Trimmed filtered set: {before_trim} -> {len(builds)} builds for scoring cap.[/cyan]"
            )

    finally:
        await cache.close()

    # Score
    score_started = time.perf_counter()
    console.print("[yellow]Scoring builds…[/yellow]")
    print(f"PROGRESS:score:0/{len(builds)}", flush=True)
    scorer = BuildScorer(cfg.weights)
    scored = scorer.score_all(builds)
    print(f"PROGRESS:score:{len(scored)}/{len(builds)}", flush=True)
    console.print(f"[green]Scored {len(scored)} builds in {_fmt_seconds(time.perf_counter() - score_started)}.[/green]")

    # Aggregate
    aggregate_started = time.perf_counter()
    console.print("[yellow]Aggregating top-quartile data…[/yellow]")
    aggregator = BuildAggregator(weights=cfg.weights)
    optimal, stats = aggregator.aggregate(scored)
    print(f"PROGRESS:aggregate:{len(builds)}/{len(builds)}", flush=True)
    console.print(
        f"[green]Aggregated {len(scored)} builds (top quartile={optimal.based_on_top_quartile}) "
        f"in {_fmt_seconds(time.perf_counter() - aggregate_started)}.[/green]"
    )

    # Optimize
    optimize_started = time.perf_counter()
    optimizer = BuildOptimizer()
    result = optimizer.optimize(optimal, stats)
    console.print(f"[green]Optimized consensus build in {_fmt_seconds(time.perf_counter() - optimize_started)}.[/green]")

    # Report
    report_started = time.perf_counter()
    if output_format == "terminal":
        render_leaderboard(scored, top_n=min(cfg.output.top_n, len(scored)))
        render_population_stats(stats)
        render_optimal(result)
    elif output_format == "json":
        path = Path(out_file) if out_file else _default_out_path(cfg, "json")
        path.parent.mkdir(parents=True, exist_ok=True)
        export_json(scored, result, stats, path)
    elif output_format == "csv":
        path = Path(out_file) if out_file else _default_out_path(cfg, "csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        export_csv(scored, path)

    console.print(
        f"[bold green]Analysis completed in {_fmt_seconds(time.perf_counter() - run_started)}[/bold green]"
    )


async def _collect_from_poeninja(cfg: OracleConfig, cache: Cache, limit: int = BUILD_CAP) -> list[Build]:
    async with PoeNinjaScraper(cfg, cache) as scraper:
        entries = await scraper.fetch_builds(limit=limit)
    return [Build(entry=e) for e in entries]


async def _resolve_pob_data_from_ninja(
    builds: list[Build], cfg: OracleConfig, cache: Cache
) -> int:
    """Visit poe.ninja character pages to discover PoB export code/links."""
    targets = [
        b for b in builds
        if not b.entry.pob_code and b.entry.ninja_url
    ]
    if not targets:
        return 0

    log.info("Resolving PoB exports for %d character pages", len(targets))
    resolved = 0
    total = len(targets)
    async with PoeNinjaScraper(cfg, cache) as scraper:
        for index, build in enumerate(targets, start=1):
            pob_code = await scraper.fetch_character_pob_code(build.entry)
            if pob_code:
                build.entry.pob_code = pob_code
                resolved += 1
                if index % 10 == 0 or index == total:
                    console.print(
                        f"[cyan]PoB page resolution progress: {index}/{total} scanned, {resolved} resolved.[/cyan]"
                    )
                continue
            # Fallback: sometimes only share URLs are exposed.
            pob_url = await scraper.fetch_character_pob_url(build.entry)
            if pob_url:
                build.entry.pob_url = pob_url
                resolved += 1
            if index % 10 == 0 or index == total:
                console.print(
                    f"[cyan]PoB page resolution progress: {index}/{total} scanned, {resolved} resolved.[/cyan]"
                )
    return resolved


async def _enrich_with_pob(
    builds: list[Build], cfg: OracleConfig, cache: Cache
) -> None:
    """Fetch PoB codes, run MCP-first analysis, then parse structural fallback.

    Phase 1:
        Decode PoB codes to XML for all targets.

    Phase 2 (primary):
        Run pob-mcp analyze_build in a concurrent pool. This is the primary
        source for scoring stats, keystones, tree efficiency, and validation.

    Phase 3 (fallback/structure):
        Parse XML with PoBParser to fill items, skill links, and passive node IDs.
        Baseline stats are only used when MCP enrichment failed for a build.
    """
    fetcher = PoBFetcher(cfg, cache)
    codes_map = await fetcher.fetch_many([b.entry for b in builds])
    available_codes = sum(1 for code in codes_map.values() if code)
    console.print(f"[cyan]PoB codes fetched for {available_codes}/{len(builds)} targets.[/cyan]")

    # Phase 1 — decode PoB XML
    decoded = 0
    decode_failed = 0
    total = len(builds)
    for index, build in enumerate(builds, start=1):
        code = codes_map.get(build.entry.character_name, "")
        if not code:
            continue
        try:
            xml_str = decode_pob_code(code)
            build.pob_xml = xml_str
            decoded += 1
        except Exception as exc:
            log.debug("Failed to decode PoB for %s: %s", build.entry.character_name, exc)
            build.parse_errors.append(str(exc))
            decode_failed += 1
        if index % 10 == 0 or index == total:
            console.print(
                f"[cyan]PoB decode progress: {index}/{total} scanned, {decoded} decoded, {decode_failed} failed.[/cyan]"
            )

    # Phase 2 — pob-mcp enrichment (primary)
    if cfg.mcp.enabled:
        try:
            from oracle.parsers.pob_mcp_integration import enrich_builds_with_mcp
            console.print(
                f"[yellow]Running pob-mcp analysis pool (size={cfg.mcp.pool_size}) for {decoded} decoded builds…[/yellow]"
            )
            enriched = await enrich_builds_with_mcp(builds, pool_size=cfg.mcp.pool_size)
            if enriched:
                log.info("pob-mcp enriched %d/%d builds", enriched, len(builds))
            else:
                log.warning("pob-mcp enrichment yielded 0 builds")
        except Exception as exc:
            log.warning("pob-mcp integration error: %s", exc)

    # Phase 3 — PoBParser structural data + stat fallback for non-MCP builds
    structure_parsed = 0
    fallback_stats = 0
    parse_failed = 0
    for index, build in enumerate(builds, start=1):
        if not build.pob_xml:
            continue
        try:
            parser = PoBParser(build.pob_xml)
            build.skills = parser.parse_skills()
            build.passive_tree = parser.parse_passive_tree()
            build.items = parser.parse_items()
            build.equipped_item_names = parser.parse_equipped_item_names()
            structure_parsed += 1
            if not build.mcp_enriched:
                build.surv_stats = parser.parse_survivability()
                build.dps_stats = parser.parse_dps()
                build.speed_stats = parser.parse_speed()
                fallback_stats += 1
        except Exception as exc:
            log.debug("Failed to parse PoB for %s: %s", build.entry.character_name, exc)
            build.parse_errors.append(str(exc))
            parse_failed += 1
        if index % 10 == 0 or index == total:
            console.print(
                f"[cyan]PoB parse progress: {index}/{total} scanned, {structure_parsed} parsed, "
                f"fallback stats={fallback_stats}, failed={parse_failed}.[/cyan]"
            )


# ── Cache sub-command group ───────────────────────────────────────────────────

@main.group()
@click.pass_context
def cache(ctx: click.Context) -> None:
    """Manage the local HTTP cache."""


@cache.command("clear")
@click.pass_context
def cache_clear(ctx: click.Context) -> None:
    """Purge all cached responses."""
    cfg: OracleConfig = ctx.obj["config"]

    async def _clear():
        c = Cache(cfg.cache_path, default_ttl=0)
        await c.connect()
        await c.purge_expired(force=True)
        await c.close()

    asyncio.run(_clear())
    console.print("[green]Cache cleared.[/green]")


@cache.command("stats")
@click.pass_context
def cache_stats(ctx: click.Context) -> None:
    """Show cache size and entry count."""
    cfg: OracleConfig = ctx.obj["config"]

    async def _stats():
        c = Cache(cfg.cache_path, default_ttl=cfg.cache_ttl_seconds)
        await c.connect()
        info = await c.info()
        await c.close()
        return info

    info = asyncio.run(_stats())
    console.print(f"Cache path   : {cfg.cache_path}")
    console.print(f"Total entries: {info['count']}")
    console.print(f"Expired      : {info['expired']}")
    console.print(f"DB size      : {info['size_mb']:.2f} MB")


# ── report command ────────────────────────────────────────────────────────────

@main.command()
@click.option("--input", "-i", "input_file", required=True, help="JSON file produced by `oracle analyze --output json`.")
@click.option("--top", "-n", default=20, show_default=True, help="Rows to show in leaderboard.")
def report(input_file: str, top: int) -> None:
    """Re-render a previously exported JSON analysis."""
    import json

    path = Path(input_file)
    if not path.exists():
        console.print(f"[red]File not found: {path}[/red]")
        sys.exit(1)

    data = json.loads(path.read_text(encoding="utf-8"))
    console.print(f"[yellow]Loaded report from {path} ({data['population']['count']} builds)[/yellow]")

    from oracle.analysis.aggregator import OptimalBuild, PopulationStats  # noqa: F401 – lazy import
    from oracle.analysis.optimizer import OptimizerResult, BuildOptimizer  # noqa: F401

    # Reconstruct lightweight summary objects for display
    pop = data["population"]
    opt_raw = data["optimal"]

    stats = PopulationStats(
        count=pop["count"],
        mean_life=pop["mean_life"],
        median_life=pop["median_life"],
        mean_es=pop["mean_es"],
        mean_ehp=pop["mean_ehp"],
        mean_dps=pop["mean_dps"],
        median_dps=pop["median_dps"],
        top_skills=pop.get("top_skills", []),
        top_ascendancy_nodes=pop.get("top_ascendancy_nodes", []),
        top_items_by_slot=pop.get("top_items_by_slot", {}),
        top_flask_types=pop.get("top_flask_types", []),
    )

    opt = OptimalBuild(
        main_skill=opt_raw.get("main_skill", ""),
        support_gems=opt_raw.get("support_gems", []),
        items_by_slot={
            slot: (info["name"], info["adoption"])
            for slot, info in opt_raw.get("items_by_slot", {}).items()
        },
        consensus_keystones=opt_raw.get("keystones", []),
        consensus_ascendancy=opt_raw.get("ascendancy", []),
        consensus_passive_ids=[],
        based_on_total=pop["count"],
        based_on_top_quartile=opt_raw.get("based_on_builds", 0),
    )

    optimizer = BuildOptimizer()
    result = optimizer.optimize(opt, stats)

    render_population_stats(stats)
    render_optimal(result)


# ── Utilities ─────────────────────────────────────────────────────────────────

def _default_out_path(cfg: OracleConfig, ext: str) -> Path:
    parts = [cfg.league.lower()]
    if cfg.filters.character_class:
        parts.append(cfg.filters.character_class.lower().replace(" ", "_"))
    if cfg.filters.skills:
        parts.append(cfg.filters.skills[0].lower().replace(" ", "_"))
    return Path("results") / f"{'_'.join(parts)}.{ext}"


def _normalize_terms(values: object) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        cleaned = values.strip().lower()
        return [cleaned] if cleaned else []

    try:
        iterable: Iterable[object] = values  # type: ignore[assignment]
    except TypeError:
        cleaned = str(values).strip().lower()
        return [cleaned] if cleaned else []

    terms: list[str] = []
    for value in iterable:
        if value is None:
            continue
        cleaned = str(value).strip().lower()
        if cleaned:
            terms.append(cleaned)
    return terms


def _contains_all_terms(corpus: Iterable[str], terms: list[str]) -> bool:
    if not terms:
        return True
    corpus_l = [s.lower() for s in corpus if s]
    return all(any(term in value for value in corpus_l) for term in terms)


def _apply_local_filters(builds: list[Build], filters: FilterConfig) -> list[Build]:
    class_filter = (filters.character_class or "").strip().lower()
    skill_terms = _normalize_terms(filters.skills)
    support_terms = _normalize_terms(filters.support_gems)
    item_terms = _normalize_terms(filters.items)

    if not (class_filter or skill_terms or support_terms or item_terms):
        return builds

    filtered: list[Build] = []
    unverifiable_skills = 0
    unverifiable_supports = 0
    unverifiable_items = 0
    for build in builds:
        build_class = (getattr(build.entry, "character_class", "") or "").strip().lower()
        if class_filter and build_class != class_filter:
            continue

        if skill_terms:
            if not build.skills:
                unverifiable_skills += 1
            else:
                active_gem_names = [g.name for g in build.skills.all_gems if not g.is_support]
                if active_gem_names and not _contains_all_terms(active_gem_names, skill_terms):
                    continue

        if support_terms:
            if not build.skills:
                unverifiable_supports += 1
            else:
                support_names = [g.name for g in build.skills.all_gems if g.is_support]
                if support_names and not _contains_all_terms(support_names, support_terms):
                    continue

        if item_terms:
            if not build.items and not build.equipped_item_names:
                unverifiable_items += 1
            else:
                item_names: list[str] = []
                for item in build.items.values():
                    if item.name:
                        item_names.append(item.name)
                    if item.base_type:
                        item_names.append(item.base_type)
                item_names.extend(build.equipped_item_names)
                if item_names and not _contains_all_terms(item_names, item_terms):
                    continue

        filtered.append(build)

    if skill_terms and unverifiable_skills:
        log.info(
            "Local filter: skill terms could not be verified for %d builds (missing parsed skill data)",
            unverifiable_skills,
        )
    if support_terms and unverifiable_supports:
        log.info(
            "Local filter: support terms could not be verified for %d builds (missing parsed skill data)",
            unverifiable_supports,
        )
    if item_terms and unverifiable_items:
        log.info(
            "Local filter: item terms could not be verified for %d builds (missing parsed item data)",
            unverifiable_items,
        )

    return filtered


if __name__ == "__main__":
    main()
