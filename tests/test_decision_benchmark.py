from __future__ import annotations

from pathlib import Path

from solid_waste_lci_agent.decision_benchmark import (
    pairwise_order_counts,
    run_fixed_benchmark,
)


ROOT = Path(__file__).resolve().parents[1]


def test_pairwise_order_counts_ignores_ties() -> None:
    exact, total = pairwise_order_counts(
        {"a": 1.0, "b": 2.0, "c": 2.0},
        {"a": 1.1, "b": 3.0, "c": 3.0},
    )
    assert (exact, total) == (2, 2)


def test_fixed_benchmark_preserves_decisions_for_covered_cases() -> None:
    result = run_fixed_benchmark(
        ROOT / "configs/fixed_paper_benchmark_v1.json",
        root=ROOT,
    )
    assert result["hash_verification"]["all_match"]
    assert result["aggregate_full_agent"]["decision_chain_coverage"] == {
        "covered": 2,
        "total": 3,
        "rate": 2 / 3,
    }
    cases = {
        item["case_id"]: item for item in result["case_results"]
    }
    copper = cases["silva2023_copper_slag_concrete"]
    assert copper["full_agent"]["field_exact"] == 48
    assert copper["full_agent"]["decision_exact"] == 2
    assert copper["scientific_application"]["decision_changed"]
    assert (
        copper["scientific_application"]["unconstrained_best"]
        == "SILVA2023_CS30"
    )
    assert (
        copper["scientific_application"]["performance_qualified_best"]
        == "SILVA2023_CS10"
    )

    membrane = cases["li2026_graphite_tailings_membrane"]
    assert membrane["full_agent"]["field_exact"] == 40
    assert membrane["full_agent"]["hotspot_exact"] == 32
    assert membrane["scientific_application"]["decision_changed"]
    assert membrane["scientific_application"]["best_per_m2"] == "GTCM-R1.24"
    assert (
        membrane["scientific_application"]["best_per_m3_treated"]
        == "GTCM-R3.63"
    )

    gpc = cases["shi2021_fly_ash_gpc"]
    assert gpc["full_agent"]["status"] == "abstained"
    assert gpc["full_agent"]["failure_stage"] == "classify_archetype"
