"""
Configuration loading for ORACLE.

Priority (highest → lowest):
  1. CLI flags
  2. ORACLE_* environment variables
  3. oracle_config.toml in CWD
  4. Built-in defaults
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class FilterConfig:
    class_name: str = ""                         # "Chieftain", "Deadeye", …

    @property
    def character_class(self) -> str:
        return self.class_name

    @character_class.setter
    def character_class(self, value: str) -> None:
        self.class_name = value
    skills: list[str] = field(default_factory=list)  # ["Righteous Fire"]
    support_gems: list[str] = field(default_factory=list)
    items: list[str] = field(default_factory=list)
    passives: list[str] = field(default_factory=list)
    atlas: list[str] = field(default_factory=list)
    bandit: str = ""
    pantheon_major: str = ""
    pantheon_minor: str = ""
    search: str = ""
    min_level: int = 90
    mode: Literal["exp", "hc", "ssf", "hcssf", "ruthless"] = "exp"


@dataclass
class MetricWeights:
    survivability: float = 0.40
    dps: float = 0.35
    speed: float = 0.10
    consistency: float = 0.15

    def __post_init__(self) -> None:
        total = self.survivability + self.dps + self.speed + self.consistency
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Metric weights must sum to 1.0, got {total:.2f}")


@dataclass
class OutputConfig:
    format: Literal["json", "csv", "text"] = "json"
    top_n: int = 10
    show_heatmap: bool = True
    output_dir: Path = Path("results")


@dataclass
class MCPConfig:
    enabled: bool = True
    pool_size: int = 4
    require_for_scoring: bool = True


@dataclass
class OracleConfig:
    league: str = "Mirage"
    cache_ttl: int = 3600     # seconds (also accessible as cache_ttl_seconds)
    cache_dir: Path = Path(".oracle_cache")

    @property
    def cache_ttl_seconds(self) -> int:
        return self.cache_ttl

    @property
    def cache_path(self) -> Path:
        return self.cache_dir / "oracle.db"

    @property
    def weights(self) -> "MetricWeights":
        return self.metrics
    # GGG OAuth (optional — unlocks character items/passive tree for all profiles)
    ggg_client_id: str = ""
    ggg_client_secret: str = ""
    # poe.ninja rate‑limit — ms between requests
    request_delay_ms: int = 800
    headless: bool = True     # Playwright headless mode
    mcp: MCPConfig = field(default_factory=MCPConfig)
    filters: FilterConfig = field(default_factory=FilterConfig)
    metrics: MetricWeights = field(default_factory=MetricWeights)
    output: OutputConfig = field(default_factory=OutputConfig)


# ── Loader ────────────────────────────────────────────────────────────────────

_DEFAULT_CONFIG_FILE = Path("oracle_config.toml")


def _as_str_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else []
    if isinstance(value, (list, tuple, set)):
        normalized: list[str] = []
        for item in value:
            if item is None:
                continue
            text = str(item).strip()
            if text:
                normalized.append(text)
        return normalized
    text = str(value).strip()
    return [text] if text else []


def load_config(config_file: Path | None = None) -> OracleConfig:
    """Load config from TOML file + environment overrides."""
    raw: dict = {}
    path = config_file or _DEFAULT_CONFIG_FILE
    if path.exists():
        with open(path, "rb") as fh:
            raw = tomllib.load(fh)

    oracle_raw = raw.get("oracle", {})
    filters_raw = raw.get("filters", {})
    weights_raw = raw.get("metrics", {}).get("weights", {})
    output_raw = raw.get("output", {})
    mcp_raw = raw.get("mcp", {})

    # Environment variable overrides
    league = os.environ.get("ORACLE_LEAGUE", oracle_raw.get("league", "Mirage"))
    cache_ttl = int(
        os.environ.get(
            "ORACLE_CACHE_TTL",
            oracle_raw.get("cache_ttl", oracle_raw.get("cache_ttl_seconds", 3600)),
        )
    )
    headless = os.environ.get("ORACLE_HEADLESS", str(oracle_raw.get("headless", True))).lower() != "false"
    ggg_client_id = os.environ.get("ORACLE_GGG_CLIENT_ID", oracle_raw.get("ggg_client_id", ""))
    ggg_client_secret = os.environ.get("ORACLE_GGG_CLIENT_SECRET", oracle_raw.get("ggg_client_secret", ""))
    mcp_enabled = os.environ.get("ORACLE_MCP_ENABLED", str(mcp_raw.get("enabled", True))).lower() != "false"
    mcp_pool_size = int(os.environ.get("ORACLE_MCP_POOL_SIZE", mcp_raw.get("pool_size", 4)))
    mcp_require_for_scoring = (
        os.environ.get(
            "ORACLE_MCP_REQUIRE_FOR_SCORING",
            str(mcp_raw.get("require_for_scoring", True)),
        ).lower() != "false"
    )

    class_name = (
        filters_raw.get("class_name")
        or filters_raw.get("character_class")
        or filters_raw.get("class")
        or ""
    )

    filters = FilterConfig(
        class_name=str(class_name).strip(),
        skills=_as_str_list(filters_raw.get("skills", [])),
        support_gems=_as_str_list(filters_raw.get("support_gems", [])),
        items=_as_str_list(filters_raw.get("items", [])),
        passives=_as_str_list(filters_raw.get("passives", [])),
        atlas=_as_str_list(filters_raw.get("atlas", [])),
        bandit=filters_raw.get("bandit", ""),
        pantheon_major=filters_raw.get("pantheon_major", ""),
        pantheon_minor=filters_raw.get("pantheon_minor", ""),
        search=filters_raw.get("search", ""),
        min_level=filters_raw.get("min_level", 90),
        mode=filters_raw.get("mode", "exp"),
    )

    metrics = MetricWeights(
        survivability=weights_raw.get("survivability", 0.40),
        dps=weights_raw.get("dps", 0.35),
        speed=weights_raw.get("speed", 0.10),
        consistency=weights_raw.get("consistency", 0.15),
    )

    output = OutputConfig(
        format=output_raw.get("format", "json"),
        top_n=output_raw.get("top_n", 10),
        show_heatmap=output_raw.get("show_heatmap", True),
        output_dir=Path(output_raw.get("output_dir", "results")),
    )

    mcp = MCPConfig(
        enabled=mcp_enabled,
        pool_size=max(1, mcp_pool_size),
        require_for_scoring=mcp_require_for_scoring,
    )

    return OracleConfig(
        league=league,
        cache_ttl=cache_ttl,
        headless=headless,
        ggg_client_id=ggg_client_id,
        ggg_client_secret=ggg_client_secret,
        mcp=mcp,
        filters=filters,
        metrics=metrics,
        output=output,
    )


def league_to_slug(league: str, mode: str) -> str:
    """Convert friendly league name + mode to poe.ninja URL slug.

    Examples:
      "Mirage", "exp"    → "mirage"
      "Mirage", "hc"     → "miragehc"
      "Mirage", "ssf"    → "miragessf"
      "Mirage", "hcssf"  → "miragehcssf"
    """
    base = league.lower().replace(" ", "")
    suffix_map = {
        "exp": "",
        "hc": "hc",
        "ssf": "ssf",
        "hcssf": "hcssf",
        "ruthless": "r",
    }
    return base + suffix_map.get(mode, "")
