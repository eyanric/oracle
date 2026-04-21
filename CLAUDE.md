# ORACLE — Developer Reference

## Project
**ORACLE** — Optimal Ranking Algorithm for Character and League Evaluation  
Path of Exile build analysis tool: collects, parses, scores, and ranks builds from poe.ninja.

## Setup

```bash
cd new-project

# Create virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# Install in editable mode with all deps
pip install -e ".[dev]"

# Install Playwright Chromium browser
playwright install chromium
```

## Running

```bash
# Analyze Righteous Fire Chieftain builds in Mirage league (terminal output)
  oracle -v analyze --league Mirage --class Chieftain --skill "Righteous Fire"

# Save as JSON
oracle analyze --league Mirage --class Chieftain --skill "Righteous Fire" --output json

# Re-render a saved JSON report
oracle report --input results/mirage_chieftain_righteous_fire.json

# Cache management
oracle cache stats
oracle cache clear

# Verbose mode (debug logging)
oracle -v analyze --league Mirage --class Chieftain --skill "Righteous Fire"
```

## Project Structure

```
new-project/
├── oracle/
│   ├── __main__.py         Click CLI entry point (commands: analyze, report, cache)
│   ├── config.py           OracleConfig dataclass + load_config()
│   ├── models/
│   │   ├── build.py        BuildEntry (raw) + Build (full resolved)
│   │   ├── item.py         Item, ItemMod, ItemSlot
│   │   ├── passive.py      PassiveNode, PassiveTree
│   │   ├── skill.py        SkillGem, SkillLink, SkillSetup
│   │   └── metrics.py      SurvivabilityStats, DPSStats, SpeedStats, EconomyStats, BuildScore
│   ├── db/
│   │   └── cache.py        Async SQLite cache with TTL (Cache class)
│   ├── collectors/
│   │   ├── poeninja.py     Playwright headless scraper for poe.ninja builds pages
│   │   ├── ggg_api.py      GGG Ladder API + OAuth2 character data
│   │   └── pobninja.py     pobb.in / pastebin PoB code downloader
│   ├── parsers/
│   │   └── pob_xml.py      Decode base64url+zlib → XML, parse into models
│   └── analysis/
│       ├── scorer.py       BuildScorer — population-normalised scoring
│       ├── aggregator.py   BuildAggregator — top-quartile consensus synthesis
│       ├── optimizer.py    BuildOptimizer — final recommendation + rationale
│       └── reporter.py     Rich terminal + JSON + CSV output
├── oracle_config.toml      Example config (copy and edit)
├── pyproject.toml          Package config, deps, entry points
└── README.md               User-facing documentation
```

## Architecture

```
poe.ninja (Playwright)  →  BuildEntry list
GGG Ladder API          →  BuildEntry list (alternative source)
pobb.in / pastebin      →  raw PoB codes
                              ↓
                        pob_xml.py  →  SurvivabilityStats, DPSStats, SkillSetup, PassiveTree, Items
                              ↓
                        BuildScorer  →  BuildScore (0-1 per dimension)
                              ↓
                        BuildAggregator  →  OptimalBuild + PopulationStats
                              ↓
                        BuildOptimizer   →  OptimizerResult + rationale
                              ↓
                        Reporter  →  terminal / JSON / CSV
```

## Data Sources

| Source | What it provides | Auth required |
|--------|-----------------|---------------|
| poe.ninja (Playwright) | Character list, class, level, PoB URLs | None (browser scrape) |
| GGG Ladder API | Rank, name, class, level, XP | None (public) |
| GGG Character API | Items, passive tree | OAuth2 (optional) |
| pobb.in | PoB XML code | None |

## Key Concepts

### PoB Code Format
URL-safe base64 → zlib decompress → UTF-8 XML  
Root element: `<PathOfBuilding>`, children: `<Build>`, `<Skills>`, `<Tree>`, `<Items>`, `<Config>`

### Scoring Algorithm
Each build is scored 0–1 on five dimensions, then weighted:
- **Survivability** (35%): EHP = Life + ES × threshold scaling; includes resistances, armour, suppress
- **DPS** (30%): Main skill DPS; normalised against population with 50M excellent threshold
- **Speed** (10%): Movement speed %, cast/attack speed, movement skill presence
- **Economy** (15%): Inverse log-scaled against 500k chaos ceiling (cheaper = better)
- **Consistency** (10%): Passive tree + item + skill overlap with top-quartile consensus

### Aggregation
1. Sort all builds by composite score
2. Take top 25% as "top quartile"
3. For each choice (passive node, gem, item): count frequency in top quartile
4. Items/gems taken by ≥40% → included in optimal build
5. Passive nodes taken by ≥50% → included in consensus tree skeleton

## Adding New Metrics
1. Add fields to the relevant stats model in `oracle/models/metrics.py`
2. Parse the new stat in `oracle/parsers/pob_xml.py` (read `<PlayerStat>` elements)
3. Add scoring logic in `oracle/analysis/scorer.py`
4. Update `MetricWeights` in config if it needs a new weight dimension

## Dependencies
Key packages:
- `playwright` — headless Chromium for JavaScript-rendered pages
- `httpx` — async HTTP client
- `aiosqlite` — async SQLite for the cache
- `lxml` — fast XML parsing for PoB data
- `click` + `rich` — CLI and terminal output
- `pydantic` — model validation
- `pandas` + `numpy` — statistical aggregation (optional, used in scorer)

## Known Limitations
- poe.ninja protobuf API (`/poe1/api/builds/{version}/search`) is not publicly accessible — Playwright scraping of the rendered HTML table is used instead
- GGG character item/passive data requires OAuth2; gracefully skipped if credentials absent
- Only characters who have submitted a PoB to pobb.in or linked one on poe.ninja will have full stat data; others are scored on ladder data only

## Environment Variables

| Variable | Description |
|----------|-------------|
| `ORACLE_LEAGUE` | Override `league` in config |
| `GGG_CLIENT_ID` | GGG OAuth client ID |
| `GGG_CLIENT_SECRET` | GGG OAuth client secret |
