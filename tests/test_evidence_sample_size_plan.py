from __future__ import annotations

from scripts.plan_evidence_readiness_sample_size import (
    build_plan,
    finite_population_proportion_sample,
)


def test_finite_population_sample_increases_with_precision() -> None:
    n_10 = finite_population_proportion_sample(
        population=300,
        margin=0.10,
    )
    n_05 = finite_population_proportion_sample(
        population=300,
        margin=0.05,
    )
    assert n_10 == 73
    assert n_05 == 169
    assert n_05 > n_10


def test_repository_plan_remains_unfrozen() -> None:
    plan = build_plan()
    assert plan["candidate_population"] == 300
    assert plan["retrieval_pilot"]["attempted"] == 18
    assert plan["retrieval_pilot"]["verified_pdf"] == 11
    assert plan["status"] == "planning_not_frozen"
    assert plan["formal_sample_size_selected"] is None
    margins = {
        row["target_margin_of_error"]: row
        for row in plan["sensitivity_table"]
    }
    assert margins[0.10]["verified_fulltexts_required"] == 73
    assert margins[0.05]["verified_fulltexts_required"] == 169
    assert (
        margins[0.05][
            "retrieval_attempts_at_pilot_lower_95ci_yield"
        ]
        > 300
    )
