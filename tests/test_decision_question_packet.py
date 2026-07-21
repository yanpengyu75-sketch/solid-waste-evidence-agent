from __future__ import annotations

from pathlib import Path

from solid_waste_lci_agent.decision_question_packet import (
    RawDecisionQuestionPacket,
    _validate_raw,
)
from solid_waste_lci_agent.ingest import ingest_document


def _raw(**overrides: object) -> RawDecisionQuestionPacket:
    payload = {
        "status": "candidate",
        "source_is_original_research": True,
        "scientific_question": (
            "Which treatment route achieved the highest metal recovery?"
        ),
        "decision_type": "top1_choice",
        "reference_choice": "Route A",
        "reference_ranking": [],
        "reference_optimum_parameters": [],
        "outcome_metric": "metal recovery",
        "alternatives": ["Route A", "Route B"],
        "required_keywords": ["treatment route", "metal recovery"],
        "evidence": [
            {
                "page": 1,
                "locator": "Results",
                "table_or_figure": None,
                "quote": (
                    "Treatment route A achieved the highest metal recovery "
                    "of 95%, "
                    "compared with 81% for Route B."
                ),
            }
        ],
        "selection_reason": "Original comparative result.",
        "abstention_reason": None,
    }
    payload.update(overrides)
    return RawDecisionQuestionPacket.model_validate(payload)


def test_valid_answer_hidden_top1_packet(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nTreatment route A achieved the highest metal recovery "
        "of 95%, "
        "compared with 81% for Route B.",
        encoding="utf-8",
    )
    issues, evidence = _validate_raw(_raw(), ingest_document(source))
    assert issues == []
    assert evidence[0].verified is True


def test_numeric_answer_leak_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nUnder the optimum temperature of 500 °C, oil yield "
        "reached 62%.",
        encoding="utf-8",
    )
    raw = _raw(
        scientific_question=(
            "Was 500 °C the optimum temperature for oil yield?"
        ),
        decision_type="optimum",
        reference_choice="500 °C",
        reference_optimum_parameters=[
            {"name": "temperature", "value": 500, "unit": "°C"}
        ],
        alternatives=[],
        required_keywords=["optimum temperature", "oil yield"],
        evidence=[
            {
                "page": 1,
                "locator": "Results",
                "table_or_figure": None,
                "quote": (
                    "Under the optimum temperature of 500 °C, oil yield "
                    "reached 62%."
                ),
            }
        ],
    )
    issues, _ = _validate_raw(raw, ingest_document(source))
    assert "answer_number_leaked_into_question:500" in issues


def test_review_or_cited_source_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nTreatment route A achieved the highest metal recovery "
        "of 95%, "
        "compared with 81% for Route B.",
        encoding="utf-8",
    )
    issues, _ = _validate_raw(
        _raw(source_is_original_research=False),
        ingest_document(source),
    )
    assert "source_not_original_research" in issues
