from __future__ import annotations

from solid_waste_lci_agent.selective_validation import (
    SelectiveValidationRow,
    evaluate_selective_validation,
)


def row(
    item_id: str,
    method: str,
    predicted: str,
    reference: str,
    score: float,
    evidence: bool | None = None,
) -> SelectiveValidationRow:
    return SelectiveValidationRow.model_validate(
        {
            "item_id": item_id,
            "method": method,
            "predicted_state": predicted,
            "reference_state": reference,
            "selection_score": score,
            "evidence_location_correct": evidence,
        }
    )


def test_selective_metrics_penalize_unsafe_acceptance() -> None:
    rows = [
        row(
            "a",
            "agent",
            "reconstructible",
            "reconstructible",
            0.9,
            True,
        ),
        row(
            "b",
            "agent",
            "decision_stress_test_ready",
            "reported_but_not_reconstructible",
            0.8,
            False,
        ),
        row(
            "c",
            "agent",
            "reported_but_not_reconstructible",
            "reported_but_not_reconstructible",
            0.4,
            True,
        ),
    ]
    result = evaluate_selective_validation(
        rows,
        evaluation_id="eval_1",
    )
    metrics = result.methods[0]
    assert metrics.coverage == 2 / 3
    assert metrics.precision_among_acceptances == 0.5
    assert metrics.unsafe_acceptance_rate == 0.5
    assert metrics.accepted_claim_recall == 1.0
    assert metrics.evidence_location_accuracy == 2 / 3
    assert (
        metrics.utility_by_incorrect_accept_penalty["10"]
        < metrics.utility_by_incorrect_accept_penalty["2"]
    )


def test_methods_must_share_paired_item_set() -> None:
    rows = [
        row(
            "a",
            "agent",
            "reconstructible",
            "reconstructible",
            0.9,
        ),
        row(
            "a",
            "direct_llm",
            "reconstructible",
            "reconstructible",
            0.9,
        ),
        row(
            "b",
            "agent",
            "reported_but_not_reconstructible",
            "reported_but_not_reconstructible",
            0.5,
        ),
    ]
    result = evaluate_selective_validation(
        rows,
        evaluation_id="eval_2",
    )
    assert result.status == "needs_review"
    assert result.paired_item_set_equal is False
    assert result.issues == ["methods_do_not_share_the_same_item_set"]


def test_risk_coverage_uses_pre_registered_selection_score() -> None:
    rows = [
        row(
            "a",
            "agent",
            "reconstructible",
            "reconstructible",
            0.9,
        ),
        row(
            "b",
            "agent",
            "reconstructible",
            "reported_but_not_reconstructible",
            0.2,
        ),
    ]
    result = evaluate_selective_validation(
        rows,
        evaluation_id="eval_3",
    )
    curve = result.methods[0].risk_coverage_curve
    assert curve[0].threshold == 0.9
    assert curve[0].coverage == 0.5
    assert curve[0].selective_risk == 0.0
    assert curve[-1].coverage == 1.0
    assert curve[-1].selective_risk == 0.5


def test_duplicate_item_within_method_is_rejected() -> None:
    rows = [
        row(
            "a",
            "agent",
            "reconstructible",
            "reconstructible",
            0.9,
        ),
        row(
            "a",
            "agent",
            "reconstructible",
            "reconstructible",
            0.8,
        ),
    ]
    try:
        evaluate_selective_validation(rows, evaluation_id="eval_4")
    except ValueError as exc:
        assert "duplicate item_id" in str(exc)
    else:
        raise AssertionError("duplicate rows must be rejected")
