# ORACLE — Optimal Ranking Algorithm for Character and League Evaluation

A Path of Exile build analysis engine that scrapes **poe.ninja** ladder data, runs **Path of Building MCP** as the primary analysis/scoring engine, and produces statistically optimal build recommendations.

---

## What it does

1. **Collect** — Fetches the top-N characters from poe.ninja matching your filter criteria (class, main skill, league, mode)
2. **Analyze (MCP-first)** — Downloads PoB exports and runs `pob-mcp` `analyze_build` for per-build stats, validation, keystones, and tree efficiency
3. **Structure fallback** — Parses PoB XML for items, passive IDs, and skill links used by consensus aggregation
4. **Score** — Evaluates every build across weighted metrics (survivability, DPS, speed, consistency) with MCP validation/tree-quality influence
5. **Aggregate** — Synthesizes the data into a recommended "optimal" build featuring the most-common high-scoring choices for each slot
6. **Report** — Outputs a ranked leaderboard, stat heatmaps, and an exportable PoB template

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
pip install -e .

# Install Playwright browsers
playwright install chromium

# Build the local pob-mcp server used by analysis
cd pob-mcp
npm install
npm run build
cd ..

# Analyze top Righteous Fire Chieftain builds in Mirage league
oracle analyze \
  --league "Mirage" \
  --class "Chieftain" \
  --skill "Righteous Fire" \
  --output results/rf_chieftain.json
```

---

## Configuration

Create `oracle_config.toml` (or use CLI flags):

```toml
[oracle]
league       = "Mirage"
# Poe.ninja first page sample is capped at 100 builds.
output_dir   = "results"
cache_ttl    = 3600         # Seconds to cache fetched data

[filters]
class        = "Chieftain"
skills       = ["Righteous Fire"]
min_level    = 90
mode         = "exp"        # exp | hc | ssf | hcssf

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
format        = "json"      # json | csv | text
top_n         = 10          # Show top N builds in report
show_heatmap  = true        # Passive tree node frequency heatmap
```

---

## Architecture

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
- **Passive tree**: Nodes taken by >50% of top-quartile builds
- **Skill gems**: Highest-frequency gem combinations in top-quartile
- **Item slots**: Most-used uniques and the best effective rare archetypes
- **Ascendancy**: Most popular notable path

---

## Prerequisites

- Python 3.11+
- Node.js (for Playwright)
- `playwright install chromium`

---

## Status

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
