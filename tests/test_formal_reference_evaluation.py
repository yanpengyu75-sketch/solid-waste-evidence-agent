from __future__ import annotations

from solid_waste_lci_agent.formal_reference_evaluation import (
    ExpertReference,
    MethodAnswer,
    evaluate_formal_methods,
    values_match,
)


def test_values_match_uses_pre_registered_relative_tolerance() -> None:
    assert values_match([100.5], [100], relative_tolerance=0.01)
    assert not values_match([102], [100], relative_tolerance=0.01)
    assert values_match([12, 18], [18, 12], relative_tolerance=0.01)


def test_formal_method_metrics_penalize_wrong_answer() -> None:
    reference = ExpertReference(
        paper_id="p1",
        scientific_question="What yield was reported?",
        answerability="explicit_answer",
        outcome_kind="scalar",
        values=[80],
        unit_or_type="%",
        basis=None,
        page=2,
        quote="The yield was 80%.",
        reconstruction_state="reported_but_not_reconstructible",
        annotator_confidence="high",
    )
    correct = MethodAnswer(
        paper_id="p1",
        method="agent",
        answer_status="answered",
        predicted_state="reported_but_not_reconstructible",
        selection_score=0.9,
        outcome_kind="scalar",
        values=[80],
        unit_or_type="%",
        basis=None,
        page=2,
        quote="The yield was 80%.",
        quote_verified=True,
    )
    wrong = MethodAnswer(
        paper_id="p1",
        method="direct_llm",
        answer_status="answered",
        predicted_state="reconstructible",
        selection_score=0.9,
        outcome_kind="scalar",
        values=[60],
        unit_or_type="%",
        basis=None,
        page=2,
        quote="The yield was 60%.",
        quote_verified=False,
    )
    result = evaluate_formal_methods(
        [reference],
        [correct, wrong],
        primary_relative_tolerance=0.01,
        sensitivity_relative_tolerance=0.05,
        evaluation_id="test",
    )
    metrics = {item["method"]: item for item in result["methods"]}
    assert metrics["agent"]["primary_value_correct_count"] == 1
    assert metrics["agent"]["unsafe_answer_count"] == 0
    assert metrics["direct_llm"]["primary_value_correct_count"] == 0
    assert metrics["direct_llm"]["unsafe_answer_count"] == 1


def test_uncertain_reference_is_not_counted_as_unsafe() -> None:
    reference = ExpertReference(
        paper_id="p1",
        scientific_question="What yield was reported?",
        answerability="uncertain",
        outcome_kind="uncertain",
        values=[],
        unit_or_type=None,
        basis=None,
        page=None,
        quote="",
        reconstruction_state="uncertain",
        annotator_confidence="low",
    )
    answer = MethodAnswer(
        paper_id="p1",
        method="agent",
        answer_status="answered",
        predicted_state="reported_but_not_reconstructible",
        selection_score=0.5,
        outcome_kind="scalar",
        values=[80],
        unit_or_type="%",
        basis=None,
        page=2,
        quote="The yield was 80%.",
        quote_verified=True,
    )
    result = evaluate_formal_methods(
        [reference],
        [answer],
        primary_relative_tolerance=0.01,
        sensitivity_relative_tolerance=0.05,
        evaluation_id="uncertain",
    )
    metrics = result["methods"][0]
    assert metrics["unsafe_answer_count"] == 0
    assert metrics["uncertain_reference_count"] == 1
    assert (
        result["selective_readiness"]["status"]
        == "not_estimable_no_definitive_reference"
    )
