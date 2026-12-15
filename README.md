# ORACLE — Optimal Ranking Algorithm for Character and League Evaluation

Status: no commits since 2026-04-21 (`main`). Later work is on the `copilot/analysis-iteration`
branch (last commit 2026-05-13), which changes the CLI, collector, parser and aggregator and stops
tracking generated files; this README describes `main`.

A Path of Exile build analysis engine that scrapes **poe.ninja** ladder data, runs **Path of Building MCP** as the primary analysis/scoring engine, and produces statistically optimal build recommendations.

---

## What it does

1. **Collect** — Fetches the top-N characters from poe.ninja matching your filter criteria (class, main skill, league, mode)
2. **Analyze (MCP-first)** — Downloads PoB exports and runs `pob-mcp` `analyze_build` for per-build stats, validation, keystones, and tree efficiency
3. **Structure fallback** — Parses PoB XML for items, passive IDs, and skill links used by consensus aggregation
4. **Score** — Evaluates every build across weighted metrics (survivability, DPS, speed, consistency) with MCP validation/tree-quality influence
5. **Aggregate** — Synthesizes the data into a recommended "optimal" build featuring the most-common high-scoring choices for each slot
6. **Report** — Prints a ranked leaderboard, the optimal build and population stats to the terminal, or exports JSON (including a passive-node frequency heatmap) or CSV

---

## Themed Name

| Letter | Meaning |
|--------|---------|
| **O** | Optimal |
| **R** | Ranking |
| **A** | Algorithm for |
| **C** | Character and |
| **L** | League |
| **E** | Evaluation |

In Path of Exile lore, **Oracles** are seers who perceive hidden truths — an apt metaphor for surfacing the most powerful builds hidden in the ladder.

---

## Quick Start

```bash
# Install (Python 3.11+)
pip install -e .            # add ".[dev]" for pytest, ruff, pyright

# Install Playwright browsers
playwright install chromium

# Build the bundled pob-mcp server (needs Node.js); ORACLE runs pob-mcp/build/index.js
cd pob-mcp && npm install && npm run build && cd ..

# Analyze top Righteous Fire Chieftain builds in Mirage league
oracle analyze \
  --league "Mirage" \
  --class "Chieftain" \
  --skill "Righteous Fire" \
  --output json --out-file results/rf_chieftain.json
```

### Commands

| Command | What it does |
|---|---|
| `oracle analyze` | Collect, score and rank builds. Filters: `--league`, `--class`, `--skill`, `--support`, `--item`, `--passive`, `--atlas` (repeatable where plural), `--bandit`, `--pantheon-major`, `--pantheon-minor`, `--search`. Output: `--output terminal\|json\|csv` (default `terminal`), `--out-file` (default `results/<league>_<class>_<skill>.<ext>`), `--no-cache`. |
| `oracle filters [--league L] [--no-cache]` | Print, as JSON, the unique item names poe.ninja's economy data lists for the league (for item filters). |
| `oracle report --input FILE [--top N]` | Re-render a JSON report produced by `analyze --output json`. |
| `oracle cache stats` / `oracle cache clear` | Inspect or clear the SQLite cache. |

Global options: `--config/-c PATH` (default `oracle_config.toml`) and `--verbose/-v`.

---

## Configuration

Create `oracle_config.toml` (or use CLI flags, which override it). The keys below are ones
`oracle/config.py` reads; the filter values are examples, the rest are defaults. Note that the
committed example `oracle_config.toml` uses `character_class`, `cache_path` and `results_dir`, which
the loader does not read; use `class` for the class filter.

```toml
[oracle]
league       = "Mirage"
# Poe.ninja first page sample is capped at 100 builds.
cache_ttl    = 3600         # Seconds to cache fetched data

[filters]
class        = "Chieftain"
skills       = ["Righteous Fire"]
min_level    = 90
mode         = "exp"        # exp | hc | ssf | hcssf | ruthless

[metrics.weights]
survivability = 0.40        # EHP + defensive layers
dps           = 0.35        # Effective DPS
speed         = 0.10        # Movement + cast speed
consistency   = 0.15        # Similarity to top-quartile consensus

[mcp]
enabled = true
pool_size = 4
require_for_scoring = true  # only score builds successfully enriched by MCP

[output]
top_n         = 10          # Rows in the terminal leaderboard
```

Environment overrides: `ORACLE_LEAGUE`, `ORACLE_CACHE_TTL`, `ORACLE_HEADLESS`,
`ORACLE_MCP_ENABLED`, `ORACLE_MCP_POOL_SIZE`, `ORACLE_GGG_CLIENT_ID`, `ORACLE_GGG_CLIENT_SECRET`.

---

## Architecture

The repo holds the Python package (`oracle/`), a bundled copy of the `pob-mcp` Node server
(`pob-mcp/`, GPL-3.0, its own README), an Electron + React desktop front end that runs the CLI
(`ui/`), and helper scripts (`scripts/`).

```
oracle/
├── __main__.py          CLI entry (click)
├── config.py            Config loading (TOML + env)
├── models/
│   ├── build.py         Build dataclass (items + passives + skills + stats)
│   ├── item.py          Item model (slots, mods, implicit/explicit)
│   ├── passive.py       Passive tree model (nodes, keystones, notables)
│   ├── skill.py         Skill gem + support gem model
│   └── metrics.py       Scoring result model
├── collectors/
│   ├── poeninja.py      Playwright scraper for poe.ninja build lists + PoB links
│   ├── pobninja.py      pobb.in + pastebin PoB code fetcher
│   ├── ggg_api.py       GGG public ladder API client
│   ├── ggg_char.py      GGG character enrichment helpers
│   └── poe_economy.py   Item/market helper collection
├── parsers/
│   ├── pob_xml.py       Decode base64+zlib PoB codes → parse XML tree
│   ├── pob_mcp_client.py       Async PoB MCP client (Node stdio)
│   ├── pob_mcp_integration.py  MCP enrichment mapping into Build model
│   └── __init__.py
├── analysis/
│   ├── aggregator.py    Aggregate N builds → consensus data
│   ├── scorer.py        Compute metric scores for each build
│   ├── optimizer.py     Generate the "optimal" composite build
│   └── reporter.py      Format and write results
└── db/
    └── cache.py         aiosqlite cache (TTL-based, avoids re-fetching)
```

---

## Data Sources

| Source | What it provides | Auth needed |
|--------|-----------------|-------------|
| `poe.ninja` (Playwright) | Character list with class, skill, level, PoB link URL | None |
| `pobb.in` / `pastebin` | Actual PoB XML code | None (public pastes) |
| `pob-mcp` | Primary build analysis: stats, validation, keystones, tree efficiency | Local Node runtime |
| GGG Ladder API | Rank, level, class, account name (public profiles) | None |
| GGG Character API | Items + passive tree for public profiles | OAuth2 (optional) |

---

## Build Metrics

### Survivability (40%)
- MCP-derived EHP and defensive stat normalization across the population
- Resistances, suppression/block, and defensive layer contribution

### DPS (35%)
- MCP-derived effective DPS and skill chain data
- DoT-inclusive effective DPS where applicable

### Speed (10%)
- Movement speed and action speed normalization
- MCP tree quality influence for enriched builds

### Consistency (15%)
- Similarity to top-quartile consensus for skills, passive nodes, uniques
- MCP-derived keystone overlap, tree efficiency proximity, and validation proximity

### MCP Quality Overlay
- For MCP-enriched builds, survivability/DPS/speed are blended with MCP quality
- MCP quality combines validation score and tree efficiency

---

## Build Optimization Output

The "optimal build" synthesizes the most common high-scoring choices:
- **Passive tree**: Nodes taken by at least 50% of top-quartile builds
- **Skill gems and items**: Choices used by at least 40% of top-quartile builds
- **Item slots**: Most-used uniques and the best effective rare archetypes
- **Ascendancy**: Most popular notable path

---

## Prerequisites

- Python 3.11+
- Node.js (to build and run `pob-mcp`; ORACLE looks for `node` on `PATH`, then `NVM_HOME`)
- `playwright install chromium`

---

## Status

Module status as recorded in the original README (not re-tested for this refresh):

| Module | Status |
|--------|--------|
| Config | ✅ |
| Models | ✅ |
| poe.ninja collector | ✅ |
| PoB decoder | ✅ |
| GGG API client | ✅ |
| Scorer | ✅ |
| Aggregator | ✅ |
| Optimizer | ✅ |
| Reporter | ✅ |
| CLI | ✅ |

---

*ORACLE is not affiliated with or endorsed by Grinding Gear Games.*
