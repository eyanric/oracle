"""oracle.analysis — Build analysis layer."""
from oracle.analysis.aggregator import BuildAggregator, OptimalBuild, PopulationStats
from oracle.analysis.optimizer import BuildOptimizer, OptimizerResult
from oracle.analysis.reporter import export_csv, export_json, render_leaderboard, render_optimal, render_population_stats
from oracle.analysis.scorer import BuildScorer

__all__ = [
    "BuildAggregator",
    "BuildOptimizer",
    "BuildScorer",
    "OptimizerResult",
    "OptimalBuild",
    "PopulationStats",
    "export_csv",
    "export_json",
    "render_leaderboard",
    "render_optimal",
    "render_population_stats",
]
