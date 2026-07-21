from __future__ import annotations

from solid_waste_lci_agent.decision_answer import (
    adapt_agent_decision_answer,
    adapt_baseline_decision_answer,
    score_machine_provisional_anchor,
)
from solid_waste_lci_agent.formal_baselines import BaselineAnswer


def _claim() -> dict:
    return {
        "claim_id": "claim_01",
        "comparative": True,
        "claim_text": {
            "value": "Route A produced the highest metal recovery",
            "status": "reported",
        },
        "material_or_waste_stream": {
            "value": "industrial residue",
            "status": "reported",
        },
        "valorization_route": {
            "value": "Route A",
            "status": "reported",
        },
        "comparator": {
            "value": "Route B",
            "status": "reported",
        },
        "reported_outcome": {
            "kind": "scalar",
            "values": [95],
            "unit_or_type": "%",
            "basis": "metal recovery",
            "evidence": {
                "page": 2,
                "locator": "Results",
                "quote": (
                    "Route A produced the highest metal recovery of 95%."
                ),
                "verified": True,
            },
        },
        "reported_conditions": [],
    }


def test_agent_adapter_does_not_require_reference() -> None:
    answer = adapt_agent_decision_answer(
        paper_id="paper_01",
        scientific_question=(
            "Which treatment route produced the highest metal recovery?"
        ),
        decision_type="top1_choice",
        run_result={"status": "completed"},
        claim_batch={"claims": [_claim()]},
    )
    assert answer.answer_status == "answered"
    assert answer.predicted_choice == (
        "Route A produced the highest metal recovery"
    )
    assert answer.source_quote_verified is True


def test_machine_provisional_choice_uses_auditable_containment() -> None:
    answer = adapt_agent_decision_answer(
        paper_id="paper_01",
        scientific_question=(
            "Which treatment route produced the highest metal recovery?"
        ),
        decision_type="top1_choice",
        run_result={"status": "completed"},
        claim_batch={"claims": [_claim()]},
    )
    result = score_machine_provisional_anchor(
        reference={
            "decision_type": "top1_choice",
            "reference_choice": "Route A",
            "reference_ranking": [],
            "reference_optimum_parameters": [],
        },
        answer=answer,
    )
    assert result["machine_provisional_anchor_agreement"] is True
    assert result["formal_accuracy_claim_allowed"] is False


def test_baseline_adapter_preserves_abstention() -> None:
    baseline = BaselineAnswer(
        method="keyword_rule",
        answer_status="abstained",
        scientific_question="Which route was preferred?",
        outcome_kind="unknown",
        values=[],
        unit_or_type=None,
        basis=None,
        locator="",
        quote="",
        self_reported_confidence=0,
        quote_verified=False,
        quote_verification_note="no candidate",
        selected_source_pages=[1],
    )
    answer = adapt_baseline_decision_answer(
        paper_id="paper_01",
        decision_type="top1_choice",
        baseline=baseline,
    )
    assert answer.answer_status == "abstained"
    assert answer.predicted_choice is None


def test_failed_method_answer_cannot_carry_payload() -> None:
    from solid_waste_lci_agent.decision_answer import DecisionMethodAnswer

    answer = DecisionMethodAnswer(
        paper_id="paper_01",
        method="direct_llm",
        scientific_question="Which route was preferred?",
        decision_type="top1_choice",
        answer_status="failed",
        predicted_choice=None,
        ranking_items=[],
        optimum_parameters=[],
        outcome_values=[],
        outcome_unit_or_type=None,
        selected_claim_id=None,
        locator="",
        quote="",
        source_quote_verified=False,
        self_reported_or_deterministic_confidence=0,
        selection_notes=["schema validation failed"],
    )
    assert answer.answer_status == "failed"
