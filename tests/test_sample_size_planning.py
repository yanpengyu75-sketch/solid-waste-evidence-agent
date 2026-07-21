from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.sample_size_planning import (
    assess_learning_curve_stability,
    build_sample_size_report,
    clustered_paper_requirement,
    find_learning_curve_plateau,
    minimum_independent_units,
    wilson_interval,
)


ROOT = Path(__file__).resolve().parents[1]


def test_wilson_interval_contains_observed_proportion() -> None:
    lower, upper = wilson_interval(10, 20)
    assert lower < 0.5 < upper


def test_conservative_precision_requires_more_units() -> None:
    narrow = minimum_independent_units(0.5, 0.05)
    wide = minimum_independent_units(0.5, 0.1)
    assert narrow > wide


def test_cluster_correlation_increases_required_papers() -> None:
    independent = clustered_paper_requirement(
        100,
        mean_fields_per_paper=20,
        within_paper_icc=0,
    )
    clustered = clustered_paper_requirement(
        100,
        mean_fields_per_paper=20,
        within_paper_icc=0.2,
    )
    assert clustered["required_papers"] > independent["required_papers"]


def test_learning_curve_stability_requires_small_recent_changes() -> None:
    points = [
        {"train_papers": 20, "mae": 8.0},
        {"train_papers": 40, "mae": 7.2},
        {"train_papers": 60, "mae": 7.1},
        {"train_papers": 80, "mae": 7.05},
    ]
    report = assess_learning_curve_stability(
        points,
        metric="mae",
        practical_tolerance=0.2,
        consecutive_intervals=2,
    )
    assert report["stable"]


def test_repository_sample_plan_is_scenario_only() -> None:
    config = json.loads(
        (ROOT / "configs/sample_size_planning_v1.json").read_text()
    )
    report = build_sample_size_report(config)
    assert report["status"] == "prepared_pending_observed_data"
    assert not report["formal_sample_size_frozen"]
    assert report["candidate_pool_size"] == 300
    assert len(report["gold_precision_scenarios"]) == 81


def test_plateau_finds_earliest_stable_paper_count() -> None:
    points = [
        {"train_papers": 5, "mae": 10.0},
        {"train_papers": 10, "mae": 8.0},
        {"train_papers": 20, "mae": 7.3},
        {"train_papers": 30, "mae": 7.0},
        {"train_papers": 40, "mae": 6.8},
    ]
    report = find_learning_curve_plateau(
        points,
        metric="mae",
        practical_tolerance=0.75,
        consecutive_intervals=2,
    )
    assert report["stable"]
    assert report["recommended_train_papers"] == 30
