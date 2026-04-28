"""
Build aggregator for ORACLE.

Takes a list of scored builds and produces:
  1. A consensus "optimal build" that collects the most common high-value choices
  2. Population statistics for each metric
  3. Passive tree node frequency counts (heatmap data)
  4. Mod frequency analysis for all rarities (craft priority guide)

Aggregation strategy:
  - Top-quartile filter: only include builds in the top 25% by composite score
  - Frequency voting: for each choice (item, gem, passive node), count occurrences
  - "Optimal" = most-common choice among top-quartile builds that is also ≥ threshold
"""
from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import mean, median, stdev
from typing import Optional

from oracle.config import MetricWeights
from oracle.models.build import Build
from oracle.models.item import Item, ItemSlot
from oracle.models.passive import PassiveNode, PassiveTree
from oracle.models.skill import SkillGem, SkillLink, SkillSetup

log = logging.getLogger(__name__)

# Minimum frequency in top-quartile builds to include in optimal build
_CONSENSUS_THRESHOLD = 0.40   # 40% of top-quartile builds must use it

# Passive node included in optimal tree if taken by ≥ threshold of top-quartile
_PASSIVE_THRESHOLD = 0.50

# Minimum frequency to include a mod in the craft priority list
_MOD_FREQ_THRESHOLD = 0.15

_NUM_RE = re.compile(r"[-+]?\d+\.?\d*")


@dataclass
class ModFrequency:
    """Frequency statistics for a single mod across builds in a slot."""
    normalized: str     # mod text with numbers replaced by '#'
    display: str        # most common literal text (e.g. "+92 to maximum Life")
    frequency: float    # fraction of builds in sample that have this mod (0–1)
    avg_value: float    # average numeric value (if mod has one)
    max_value: float    # maximum numeric value seen
    is_craftable: bool  # True if any build had it as a crafted (bench) mod


@dataclass
class UniqueItemModSummary:
    item_name: str
    adoption: float
    mods: list[ModFrequency] = field(default_factory=list)


@dataclass
class PopulationStats:
    """Descriptive statistics across the analyzed population."""
    count: int = 0
    # Survivability
    mean_life: float = 0.0
    median_life: float = 0.0
    mean_es: float = 0.0
    mean_ehp: float = 0.0
    # DPS
    mean_dps: float = 0.0
    median_dps: float = 0.0
    # Skill usage
    top_skills: list[tuple[str, float]] = field(default_factory=list)        # (name, frequency)
    # Passive node heatmap: {node_id: frequency 0.0-1.0}
    node_frequencies: dict[int, float] = field(default_factory=dict)
    # Ascendancy choice frequency
    top_ascendancy_nodes: list[tuple[str, float]] = field(default_factory=list)
    # Top unique item choices per slot (all builds)
    top_items_by_slot: dict[str, list[tuple[str, float]]] = field(default_factory=dict)
    # Flask base-type usage frequency (all builds), e.g. Quicksilver Flask
    top_flask_types: list[tuple[str, float]] = field(default_factory=list)
    # Unique item modifier summaries per slot
    top_unique_item_mods_by_slot: dict[str, list[UniqueItemModSummary]] = field(default_factory=dict)
    # Rare/Magic base type frequency per slot (top-quartile)
    top_rare_bases_by_slot: dict[str, list[tuple[str, float]]] = field(default_factory=dict)
    # Mod frequency per slot (top-quartile) — all rarities
    top_mods_by_slot: dict[str, list[ModFrequency]] = field(default_factory=dict)
    # Keystone names from pob-mcp tree analysis (top-quartile, with frequency)
    top_keystones: list[tuple[str, float]] = field(default_factory=list)
    # Mean build validation score (0–10) across all builds with pob-mcp data
    mean_validation_score: float = 0.0
    mean_tree_efficiency: float = 0.0
    median_tree_efficiency: float = 0.0
    mcp_coverage: float = 0.0


@dataclass
class OptimalBuild:
    """
    The synthesized optimal build produced by the aggregator.
    Summarises the most common high-scoring choices.
    """
    main_skill: str = ""
    support_gems: list[str] = field(default_factory=list)
    # Most common item for each slot (name, % adoption) — all rarities
    items_by_slot: dict[str, tuple[str, float]] = field(default_factory=dict)
    # All passive nodes taken by ≥ PASSIVE_THRESHOLD of top builds
    consensus_passive_ids: list[int] = field(default_factory=list)
    # Keystones
    consensus_keystones: list[str] = field(default_factory=list)
    # Ascendancy nodes
    consensus_ascendancy: list[str] = field(default_factory=list)
    # Based on how many builds (total and top-quartile)
    based_on_total: int = 0
    based_on_top_quartile: int = 0
    # Craft priority: per-slot list of most-wanted mods from top-quartile analysis
    craft_priorities: dict[str, list[ModFrequency]] = field(default_factory=dict)

    def summary(self) -> str:
        lines = [
            f"=== ORACLE Optimal Build (based on {self.based_on_top_quartile} top-tier builds) ===",
            f"Main Skill : {self.main_skill}",
            f"Supports   : {', '.join(self.support_gems[:6])}",
            "Items:",
        ]
        for slot, (name, pct) in self.items_by_slot.items():
            lines.append(f"  {slot:<16} {name} ({pct:.0%} adoption)")
        lines.append("Keystones:")
        for k in self.consensus_keystones:
            lines.append(f"  {k}")
        lines.append("Ascendancy Nodes:")
        for a in self.consensus_ascendancy:
            lines.append(f"  {a}")
        return "\n".join(lines)


class BuildAggregator:
    def __init__(
        self,
        consensus_threshold: float = _CONSENSUS_THRESHOLD,
        weights: Optional[MetricWeights] = None,
    ) -> None:
        self._threshold = consensus_threshold
        self._weights = weights or MetricWeights()

    def aggregate(self, builds: list[Build]) -> tuple[OptimalBuild, PopulationStats]:
        """
        Aggregate a list of scored builds → (OptimalBuild, PopulationStats).
        Builds must have build.score populated.
        """
        if not builds:
            return OptimalBuild(), PopulationStats()

        # Sort by score to identify top quartile
        scored = [b for b in builds if b.score]
        scored.sort(key=lambda b: b.score.total, reverse=True)  # type: ignore[union-attr]
        cutoff = max(1, len(scored) // 4)
        top_quartile = scored[:cutoff]

        log.info(
            "Aggregating: %d total builds, %d in top quartile",
            len(scored),
            len(top_quartile),
        )

        # Compute consistency scores for all builds against top-quartile consensus
        top_skill = self._most_common_main_skill(top_quartile)
        skill_count = sum(
            1 for b in top_quartile
            if b.dps_stats and top_skill and top_skill.lower() in b.dps_stats.main_skill_name.lower()
        )
        top_skill_freq = skill_count / max(len(top_quartile), 1)

        for build in scored:
            if build.score:
                build.score.consistency = self._compute_consistency(
                    build, top_quartile, top_skill
                )
                build.score.total = (
                    build.score.survivability * self._weights.survivability
                    + build.score.dps * self._weights.dps
                    + build.score.speed * self._weights.speed
                    + build.score.consistency * self._weights.consistency
                )

        optimal = self._build_optimal(top_quartile, len(scored))
        stats = self._compute_stats(scored, top_quartile)

        return optimal, stats

    # ── Optimal build synthesis ───────────────────────────────────────────────

    def _build_optimal(self, top: list[Build], total: int) -> OptimalBuild:
        opt = OptimalBuild(
            based_on_total=total,
            based_on_top_quartile=len(top),
        )
        n = max(len(top), 1)

        # Main skill
        opt.main_skill = self._most_common_main_skill(top)

        # Support gems for main skill
        support_counter: Counter[str] = Counter()
        for b in top:
            if not b.skills:
                continue
            link = b.skills.find_skill(opt.main_skill) if opt.main_skill else None
            if link:
                for gem in link.support_gems:
                    support_counter[gem.name] += 1
        opt.support_gems = [
            name for name, cnt in support_counter.most_common(6)
            if cnt / n >= self._threshold
        ]

        # Items by slot — track all rarities, prefer Unique, then most-common Rare name
        for slot in ItemSlot:
            counter: Counter[str] = Counter()
            for b in top:
                item = b.items.get(slot)
                if item and item.rarity == "Unique":
                    counter[item.name] += 1
            if counter:
                best_name, best_cnt = counter.most_common(1)[0]
                if best_cnt / n >= self._threshold:
                    opt.items_by_slot[slot.value] = (best_name, best_cnt / n)
                    continue
            # No consensus unique — fall back to most common Rare/Magic base type
            rare_counter: Counter[str] = Counter()
            for b in top:
                item = b.items.get(slot)
                if item and item.rarity in ("Rare", "Magic"):
                    rare_counter[item.base_type] += 1
            if rare_counter:
                best_base, best_cnt = rare_counter.most_common(1)[0]
                if best_cnt / n >= self._threshold:
                    opt.items_by_slot[slot.value] = (
                        f"{best_base} (rare)", best_cnt / n
                    )

        # Passive nodes
        node_counter: Counter[int] = Counter()
        for b in top:
            if b.passive_tree:
                for node_id in b.passive_tree.allocated_nodes:
                    node_counter[node_id] += 1
        opt.consensus_passive_ids = [
            nid for nid, cnt in node_counter.items()
            if cnt / n >= _PASSIVE_THRESHOLD
        ]

        # Keystones — prefer pob-mcp keystone names (build.keystones) when
        # available; fall back to passive_tree.keystones from PoBParser.
        keystone_counter: Counter[str] = Counter()
        for b in top:
            if b.keystones:
                for name in b.keystones:
                    keystone_counter[name] += 1
            elif b.passive_tree:
                for node in b.passive_tree.keystones:
                    keystone_counter[node.name] += 1
        opt.consensus_keystones = [
            name for name, cnt in keystone_counter.most_common()
            if cnt / n >= self._threshold
        ]

        # Ascendancy nodes — prefer pob-mcp ascendancy_nodes list when available
        asc_counter: Counter[str] = Counter()
        for b in top:
            # pob-mcp populates build.keystones but not a separate asc list on Build;
            # ascendancy nodes still come from passive_tree when available
            if b.passive_tree:
                for node in b.passive_tree.ascendancy_nodes:
                    asc_counter[node.name] += 1
        opt.consensus_ascendancy = [
            name for name, cnt in asc_counter.most_common()
            if cnt / n >= self._threshold
        ]

        # Craft priorities: per-slot mod frequencies from top-quartile builds.
        # Skip slots where the consensus recommendation is a unique item — unique
        # mods are fixed and showing them provides no actionable craft guidance.
        all_craft = _compute_mod_frequencies(top)
        unique_slots = {
            slot
            for slot, (name, _) in opt.items_by_slot.items()
            if not name.endswith(" (rare)")
        }
        opt.craft_priorities = {
            slot: mods
            for slot, mods in all_craft.items()
            if slot not in unique_slots
        }

        return opt

    # ── Population statistics ─────────────────────────────────────────────────

    def _compute_stats(self, all_builds: list[Build], top: list[Build]) -> PopulationStats:
        n = max(len(all_builds), 1)
        top_n = max(len(top), 1)

        lives = [b.surv_stats.life for b in all_builds if b.surv_stats]
        eses = [b.surv_stats.energy_shield for b in all_builds if b.surv_stats]
        ehps = [b.surv_stats.effective_hp for b in all_builds if b.surv_stats]
        dpses = [b.dps_stats.effective_dps for b in all_builds if b.dps_stats]

        # Skill name frequency
        skill_counter: Counter[str] = Counter()
        for b in all_builds:
            if b.dps_stats and b.dps_stats.main_skill_name:
                skill_counter[b.dps_stats.main_skill_name] += 1
        top_skills = [(name, cnt / n) for name, cnt in skill_counter.most_common(10)]

        # Passive node frequencies (top quartile only for heatmap relevance)
        node_counter: Counter[int] = Counter()
        for b in top:
            if b.passive_tree:
                for node_id in b.passive_tree.allocated_nodes:
                    node_counter[node_id] += 1
        node_freqs = {nid: cnt / top_n for nid, cnt in node_counter.items()}

        # Ascendancy node frequencies
        asc_counter: Counter[str] = Counter()
        for b in all_builds:
            if b.passive_tree:
                for node in b.passive_tree.ascendancy_nodes:
                    asc_counter[node.name] += 1
        top_asc = [(name, cnt / n) for name, cnt in asc_counter.most_common(20)]

        # Top items by slot — Unique items only, all builds
        top_items: dict[str, list[tuple[str, float]]] = {}
        for slot in ItemSlot:
            counter: Counter[str] = Counter()
            for b in all_builds:
                item = b.items.get(slot)
                if item and item.rarity == "Unique":
                    counter[item.name] += 1
            if counter:
                top_items[slot.value] = [
                    (name, cnt / n) for name, cnt in counter.most_common(5)
                ]

        # Flask type frequencies (all builds), counting a type at most once per build
        flask_counter: Counter[str] = Counter()
        for b in all_builds:
            build_flask_types: set[str] = set()
            for slot, item in b.items.items():
                if not slot.value.startswith("Flask"):
                    continue
                flask_type = _extract_flask_type(item)
                if flask_type:
                    build_flask_types.add(flask_type)
            for flask_type in build_flask_types:
                flask_counter[flask_type] += 1
        top_flask_types = [
            (name, cnt / n) for name, cnt in flask_counter.most_common(12)
        ]

        # Rare/Magic base types per slot (top-quartile)
        top_rare_bases: dict[str, list[tuple[str, float]]] = {}
        top_n = max(len(top), 1)
        for slot in ItemSlot:
            base_counter: Counter[str] = Counter()
            for b in top:
                item = b.items.get(slot)
                if item and item.rarity in ("Rare", "Magic"):
                    base_counter[item.base_type] += 1
            if base_counter:
                top_rare_bases[slot.value] = [
                    (base, cnt / top_n) for base, cnt in base_counter.most_common(5)
                ]

        # Unique item modifier summaries per slot
        top_unique_mods = _compute_unique_item_mod_summaries(all_builds)

        # Mod frequencies across top-quartile (for craft priority display)
        top_mods = _compute_mod_frequencies(top)

        # Keystone frequencies from pob-mcp data (top-quartile builds)
        keystone_counter: Counter[str] = Counter()
        for b in top:
            for ks in b.keystones:
                keystone_counter[ks] += 1
        top_keystones = [
            (name, cnt / top_n) for name, cnt in keystone_counter.most_common(20)
        ]

        # Mean validation score (builds with pob-mcp data only)
        val_scores = [
            b.validation_score for b in all_builds if b.validation_score > 0
        ]
        mean_val = mean(val_scores) if val_scores else 0.0

        tree_eff = [
            b.tree_efficiency for b in all_builds if b.tree_efficiency > 0
        ]

        mcp_coverage = (
            sum(1 for b in all_builds if b.mcp_enriched) / max(len(all_builds), 1)
        )

        return PopulationStats(
            count=len(all_builds),
            mean_life=mean(lives) if lives else 0.0,
            median_life=median(lives) if lives else 0.0,
            mean_es=mean(eses) if eses else 0.0,
            mean_ehp=mean(ehps) if ehps else 0.0,
            mean_dps=mean(dpses) if dpses else 0.0,
            median_dps=median(dpses) if dpses else 0.0,

            top_skills=top_skills,
            node_frequencies=node_freqs,
            top_ascendancy_nodes=top_asc,
            top_items_by_slot=top_items,
            top_flask_types=top_flask_types,
            top_unique_item_mods_by_slot=top_unique_mods,
            top_rare_bases_by_slot=top_rare_bases,
            top_mods_by_slot=top_mods,
            top_keystones=top_keystones,
            mean_validation_score=mean_val,
            mean_tree_efficiency=mean(tree_eff) if tree_eff else 0.0,
            median_tree_efficiency=median(tree_eff) if tree_eff else 0.0,
            mcp_coverage=mcp_coverage,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _most_common_main_skill(builds: list[Build]) -> str:
        counter: Counter[str] = Counter()
        for b in builds:
            if b.dps_stats and b.dps_stats.main_skill_name:
                counter[b.dps_stats.main_skill_name] += 1
        return counter.most_common(1)[0][0] if counter else ""

    @staticmethod
    def _compute_consistency(
        build: Build,
        top_quartile: list[Build],
        top_skill: str,
    ) -> float:
        """
        0–1 score measuring how similar this build is to the top-quartile consensus.
        """
        if not top_quartile:
            return 0.5
        n = len(top_quartile)
        score = 0.0

        # Skill consistency (25%)
        if build.dps_stats and top_skill:
            if top_skill.lower() in build.dps_stats.main_skill_name.lower():
                score += 0.25

        # Passive tree consistency (30%)
        top_node_counts: Counter[int] = Counter()
        for b in top_quartile:
            if b.passive_tree:
                for nid in b.passive_tree.allocated_nodes:
                    top_node_counts[nid] += 1
        if build.passive_tree and top_node_counts:
            top_nodes = {nid for nid, cnt in top_node_counts.items() if cnt / n >= _PASSIVE_THRESHOLD}
            if top_nodes:
                build_nodes = set(build.passive_tree.allocated_nodes)
                overlap = len(build_nodes & top_nodes) / len(top_nodes)
                score += 0.30 * overlap

        # Item consistency (25%)
        top_item_names: set[str] = set()
        for b in top_quartile:
            for item in b.items.values():
                if item.rarity == "Unique":
                    top_item_names.add(item.name)
        if top_item_names and build.items:
            build_unique_names = {
                item.name for item in build.items.values() if item.rarity == "Unique"
            }
            if build_unique_names:
                overlap = len(build_unique_names & top_item_names) / max(len(top_item_names), 1)
                score += 0.25 * min(overlap * 3, 1.0)

        # Keystone overlap from MCP analysis (10%)
        top_keystones: set[str] = set()
        for b in top_quartile:
            for ks in b.keystones:
                top_keystones.add(ks)
        if top_keystones and build.keystones:
            overlap = len(set(build.keystones) & top_keystones) / len(top_keystones)
            score += 0.10 * overlap

        # Tree efficiency proximity to top-quartile mean (5%)
        top_tree_values = [b.tree_efficiency for b in top_quartile if b.tree_efficiency > 0]
        if top_tree_values and build.tree_efficiency > 0:
            top_tree_mean = mean(top_tree_values)
            gap = abs(build.tree_efficiency - top_tree_mean)
            score += 0.05 * max(0.0, 1.0 - gap)

        # Validation quality proximity to top-quartile mean (5%)
        top_val_values = [b.validation_score for b in top_quartile if b.validation_score > 0]
        if top_val_values and build.validation_score > 0:
            top_val_mean = mean(top_val_values)
            val_gap = abs(build.validation_score - top_val_mean) / 10.0
            score += 0.05 * max(0.0, 1.0 - val_gap)

        return min(score, 1.0)


# ── Module-level helpers ──────────────────────────────────────────────────────

def _compute_mod_frequencies(builds: list[Build]) -> dict[str, list[ModFrequency]]:
    """
    For each item slot, compute frequency statistics for every mod observed
    across the given builds.  Returns a dict: slot_value → [ModFrequency, …]
    sorted by frequency descending.  Only mods appearing in ≥ _MOD_FREQ_THRESHOLD
    of builds that have an item in that slot are included.
    """
    # slot → norm_text → {count, values, displays_counter, craftable}
    slot_data: dict[str, dict[str, dict]] = defaultdict(
        lambda: defaultdict(lambda: {
            "count": 0,
            "values": [],
            "displays": Counter(),
            "craftable": False,
        })
    )
    # Also track how many builds have *any* item in each slot
    slot_build_count: Counter[str] = Counter()

    for build in builds:
        for slot, item in build.items.items():
            slot_key = slot.value
            slot_build_count[slot_key] += 1
            for mod in item.all_mods:
                norm = _NUM_RE.sub("#", mod.text)
                entry = slot_data[slot_key][norm]
                entry["count"] += 1
                entry["displays"][mod.text] += 1
                if mod.values:
                    entry["values"].extend(mod.values)
                if mod.mod_type == "crafted":
                    entry["craftable"] = True

    result: dict[str, list[ModFrequency]] = {}
    for slot_key, mods_info in slot_data.items():
        n = max(slot_build_count[slot_key], 1)
        freq_list: list[ModFrequency] = []
        for norm_text, info in mods_info.items():
            freq = info["count"] / n
            if freq < _MOD_FREQ_THRESHOLD:
                continue
            vals: list[float] = info["values"]
            display_text: str = (
                info["displays"].most_common(1)[0][0]
                if info["displays"]
                else norm_text
            )
            freq_list.append(ModFrequency(
                normalized=norm_text,
                display=display_text,
                frequency=freq,
                avg_value=mean(vals) if vals else 0.0,
                max_value=max(vals) if vals else 0.0,
                is_craftable=info["craftable"],
            ))
        freq_list.sort(key=lambda m: m.frequency, reverse=True)
        result[slot_key] = freq_list[:25]  # cap at 25 mods per slot

    return result


def _extract_flask_type(item: Item) -> str | None:
    """Extract canonical flask base type, e.g. 'Quicksilver Flask'."""
    for text in (item.base_type, item.name):
        if not text:
            continue
        match = re.search(r"([A-Za-z][A-Za-z' -]* Flask)", text)
        if match:
            words = match.group(1).split()
            if len(words) >= 2 and words[-1].lower() == "flask":
                return f"{words[-2]} {words[-1]}"
            return " ".join(words)
    return None


def _compute_unique_item_mod_summaries(builds: list[Build]) -> dict[str, list[UniqueItemModSummary]]:
    item_slots: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(lambda: {
        "count": 0,
        "mod_counts": Counter(),
        "mod_displays": defaultdict(Counter),
        "mod_values": defaultdict(list),
    }))

    for build in builds:
        for slot, item in build.items.items():
            if item.rarity != "Unique":
                continue
            slot_key = slot.value
            summary = item_slots[slot_key][item.name]
            summary["count"] += 1
            for mod in item.all_mods:
                norm = _NUM_RE.sub("#", mod.text)
                # Skip internal PoB base-percentile roll quality stats
                if "BasePercentile" in norm:
                    continue
                summary["mod_counts"][norm] += 1
                # Track display text per-norm so each mod picks its own best label
                summary["mod_displays"][norm][mod.text] += 1
                if mod.values:
                    summary["mod_values"][norm].extend(mod.values)

    result: dict[str, list[UniqueItemModSummary]] = {}
    total_builds = max(len(builds), 1)

    for slot_key, items in item_slots.items():
        entries: list[UniqueItemModSummary] = []
        for item_name, data in items.items():
            count = data["count"]
            if count < 1:
                continue
            mods: list[ModFrequency] = []
            for norm_text, mod_count in data["mod_counts"].items():
                frequency = mod_count / count
                # No threshold for unique item mods — the whole point of this
                # section is variance analysis, e.g. random keystones on
                # Skin of the Lords where each keystone may appear in only 1-5%
                # of builds.
                values = data["mod_values"][norm_text]
                displays_for_norm: Counter = data["mod_displays"][norm_text]
                display = displays_for_norm.most_common(1)[0][0] if displays_for_norm else norm_text
                mods.append(ModFrequency(
                    normalized=norm_text,
                    display=display,
                    frequency=frequency,
                    avg_value=mean(values) if values else 0.0,
                    max_value=max(values) if values else 0.0,
                    is_craftable=False,
                ))
            if not mods:
                continue
            mods.sort(key=lambda m: m.frequency, reverse=True)
            entries.append(UniqueItemModSummary(
                item_name=item_name,
                adoption=count / total_builds,
                mods=mods[:40],
            ))
        if entries:
            entries.sort(key=lambda e: e.adoption, reverse=True)
            result[slot_key] = entries[:10]
    return result
