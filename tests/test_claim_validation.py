from __future__ import annotations

import pytest

from solid_waste_lci_agent.claim_validation import (
    run_readiness_perturbation_suite,
    score_outcome_against_anchor,
)
from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    EvidenceAnchor,
    EvidenceLinkedCondition,
    ReportedOutcome,
    TextClaimComponent,
)


def evidence() -> EvidenceAnchor:
    return EvidenceAnchor(
        page=5,
        locator="Table 1",
        table_or_figure="Table 1",
        quote="The independently verified result appears in Table 1.",
        verified=True,
    )


def outcome(
    kind: str,
    values: list,
    *,
    unit: str = "%",
    basis: str = "dry feed mass",
) -> ReportedOutcome:
    return ReportedOutcome(
        kind=kind,
        values=values,
        unit_or_type=unit,
        basis=basis,
        evidence=evidence(),
    )


def component(value: str) -> TextClaimComponent:
    return TextClaimComponent(
        value=value,
        status="reported",
        evidence=evidence(),
    )


def reconstructible_claim(*, comparative: bool = True) -> ClaimReadinessInput:
    return ClaimReadinessInput(
        claim_id="claim_test",
        comparative=comparative,
        claim_text=component("Route A has the reported outcome."),
        material_or_waste_stream=component("waste feed"),
        valorization_route=component("route A"),
        reported_outcome=outcome("scalar", [28.98]),
        conditions_status="reported",
        reported_conditions=[
            EvidenceLinkedCondition(
                name="temperature",
                value=500,
                unit="degC",
                evidence=evidence(),
            )
        ],
        comparator=component("route B") if comparative else None,
        reconstruction_reference="reported_table",
        required_reconstruction_inputs_complete=True,
        boundary_status="reported",
        uncertainty_status="reported",
        available_stressors=(
            ["electricity_background"] if comparative else []
        ),
    )


def test_scalar_anchor_score() -> None:
    score = score_outcome_against_anchor(
        outcome("scalar", [29.0]),
        outcome("scalar", [28.98]),
        relative_tolerance=0.01,
    )
    assert score.comparable is True
    assert score.within_tolerance is True
    assert score.metrics["absolute_error"] == pytest.approx(0.02)


def test_range_anchor_score_uses_interval_overlap() -> None:
    score = score_outcome_against_anchor(
        outcome("range", [16.0, 20.0]),
        outcome("range", [15.0, 20.0]),
        relative_tolerance=0.1,
    )
    assert score.within_tolerance is True
    assert score.metrics[
        "interval_intersection_over_union"
    ] == pytest.approx(0.8)


def test_replicate_scoring_is_order_invariant() -> None:
    score = score_outcome_against_anchor(
        outcome("replicates", [28.3, 28.2, 27.8]),
        outcome("replicates", [27.8, 28.3, 28.2]),
    )
    assert score.within_tolerance is True
    assert score.metrics["order_invariant_value_mae"] == pytest.approx(0)


def test_curve_anchor_score_interpolates_shared_domain() -> None:
    score = score_outcome_against_anchor(
        outcome(
            "curve",
            [[0, 0], [2, 4]],
            unit="yield curve",
        ),
        outcome(
            "curve",
            [[0, 0], [1, 2], [2, 4]],
            unit="yield curve",
        ),
    )
    assert score.comparable is True
    assert score.within_tolerance is True
    assert score.metrics["interpolated_rmse"] == pytest.approx(0)


def test_ranking_anchor_score_reports_top_choice_and_tau() -> None:
    score = score_outcome_against_anchor(
        outcome(
            "ranking",
            ["route_a", "route_c", "route_b"],
            unit="ordered routes",
            basis="one tonne waste",
        ),
        outcome(
            "ranking",
            ["route_a", "route_b", "route_c"],
            unit="ordered routes",
            basis="one tonne waste",
        ),
    )
    assert score.metrics["top_choice_match"] is True
    assert score.metrics["kendall_tau_on_common_items"] == pytest.approx(
        1 / 3
    )
    assert score.within_tolerance is False


def test_optimum_anchor_score_compares_parameters() -> None:
    score = score_outcome_against_anchor(
        outcome(
            "optimum",
            [
                {"name": "temperature", "value": 505, "unit": "degC"},
                {"name": "duration", "value": 15, "unit": "min"},
            ],
            unit="parameter set",
            basis="reported experimental design",
        ),
        outcome(
            "optimum",
            [
                {"name": "temperature", "value": 500, "unit": "degC"},
                {"name": "duration", "value": 15, "unit": "min"},
            ],
            unit="parameter set",
            basis="reported experimental design",
        ),
        relative_tolerance=0.02,
    )
    assert score.within_tolerance is True
    assert score.metrics["variable_match"] is True


def test_mismatched_basis_is_not_comparable() -> None:
    score = score_outcome_against_anchor(
        outcome("scalar", [20], basis="wet mass"),
        outcome("scalar", [20], basis="dry mass"),
    )
    assert score.comparable is False
    assert "reference_basis_mismatch" in score.issues


def test_controlled_perturbation_suite_passes_expected_fail_closed_states() -> None:
    suite = run_readiness_perturbation_suite(
        reconstructible_claim(comparative=True)
    )
    assert suite.base_state == "decision_stress_test_ready"
    assert suite.total_cases == 5
    assert suite.all_passed is True
    assert {
        item.perturbation_id: item.observed_state
        for item in suite.cases
    } == {
        "unverify_outcome_evidence": "not_quantitatively_assessable",
        "remove_reference_basis": "reported_but_not_reconstructible",
        "remove_required_conditions": (
            "reported_but_not_reconstructible"
        ),
        "introduce_source_conflict": (
            "reported_but_not_reconstructible"
        ),
        "remove_comparator": "reconstructible",
    }
