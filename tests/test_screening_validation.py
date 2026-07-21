from __future__ import annotations

from solid_waste_lci_agent.screening_validation import (
    HUMAN_REFERENCE_FIELDS,
    build_human_reference_rows,
    score_screening_predictions,
    select_screening_validation_rows,
    title_risk,
)


def test_title_risk_marks_review_and_backfill() -> None:
    assert title_risk("A review of waste concrete")
    assert title_risk("Strength of cemented tailings backfill")
    assert not title_risk("Experimental slag concrete mixtures")


def test_validation_selection_is_deterministic_and_balanced() -> None:
    rows = [
        {
            "paper_id": f"p{i}",
            "title": "Review paper" if i == 0 else f"Experiment {i}",
            "waste_class": f"class{i % 3}",
        }
        for i in range(12)
    ]
    first = select_screening_validation_rows(
        rows,
        target=7,
        seed=42,
        risk_target=1,
    )
    second = select_screening_validation_rows(
        rows,
        target=7,
        seed=42,
        risk_target=1,
    )
    assert first == second
    assert len(first) == 7
    assert "p0" in {row["paper_id"] for row in first}


def test_human_reference_packet_is_blinded() -> None:
    rows = build_human_reference_rows(
        [
            {
                "paper_id": "p1",
                "doi": "10.1/p1",
                "title": "Example",
                "waste_class": "slag",
                "source_path": "paper.pdf",
                "screening_decision": "include_candidate",
            }
        ]
    )
    assert list(rows[0]) == HUMAN_REFERENCE_FIELDS
    assert "screening_decision" not in rows[0]
    assert rows[0]["reference_decision"] == ""


def test_score_screening_validation_reports_abstention_and_metrics() -> None:
    predictions = [
        {"paper_id": "p1", "screening_decision": "include_candidate"},
        {"paper_id": "p2", "screening_decision": "exclude_candidate"},
        {"paper_id": "p3", "screening_decision": "needs_review"},
        {"paper_id": "p4", "screening_decision": "include_candidate"},
    ]
    references = [
        {"paper_id": "p1", "reference_decision": "include"},
        {"paper_id": "p2", "reference_decision": "exclude"},
        {"paper_id": "p3", "reference_decision": "include"},
        {"paper_id": "p4", "reference_decision": "exclude"},
    ]
    report = score_screening_predictions(predictions, references)
    assert report["status"] == "complete"
    assert report["automation_coverage"] == 0.75
    assert report["include_precision"] == 0.5
    assert report["include_recall"] == 0.5
    assert report["resolved_accuracy"] == 2 / 3
    assert report["counts"] == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}


def test_score_screening_validation_blocks_incomplete_reference() -> None:
    report = score_screening_predictions(
        [{"paper_id": "p1", "screening_decision": "needs_review"}],
        [{"paper_id": "p1", "reference_decision": ""}],
    )
    assert report["status"] == "blocked_pending_human_reference"
    assert report["missing_reference_paper_ids"] == ["p1"]
