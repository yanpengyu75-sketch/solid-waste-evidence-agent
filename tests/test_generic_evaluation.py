from __future__ import annotations

from solid_waste_lci_agent.generic_evaluation import (
    match_generic_fields,
    score_generic_fields,
    validate_completed_gold,
)


def gold_row(**overrides):
    row = {
        "paper_id": "p1",
        "process_family": "thermal",
        "annotation_row_id": "p1::1",
        "field_scope": "flow",
        "object_name": "waste plastic",
        "object_role_or_type": "waste_feed",
        "field_name": "quantity",
        "value": "1",
        "unit": "kg",
        "field_status": "reported",
        "evidence_page": "1",
        "evidence_locator": "page 1",
        "evidence_quote": "One kilogram of waste plastic was used.",
    }
    row.update(overrides)
    return row


def prediction_row(**overrides):
    row = {
        "paper_id": "p1",
        "process_family": "thermal",
        "field_scope": "flow",
        "object_name": "waste plastics",
        "object_role_or_type": "waste_feed",
        "field_name": "quantity",
        "value": 1000,
        "unit": "g",
        "field_status": "reported",
        "evidence_quote": "One kilogram of waste plastic was used.",
        "evidence_verified": True,
    }
    row.update(overrides)
    return row


def test_completed_gold_requires_every_expected_paper() -> None:
    issues = validate_completed_gold([gold_row()], {"p1", "p2"})
    assert any("p2" in issue for issue in issues)


def test_generic_matching_uses_scope_field_and_fuzzy_object_name() -> None:
    matching = match_generic_fields([gold_row()], [prediction_row()])
    assert len(matching["matches"]) == 1
    assert matching["matches"][0]["similarity"] >= 0.55


def test_generic_scoring_canonicalizes_units() -> None:
    scored = score_generic_fields(
        [gold_row()],
        [prediction_row()],
        documents={},
    )
    assert scored["metrics"]["true_positive_fields"] == 1
    assert scored["metrics"]["field_precision"] == 1.0
    assert scored["metrics"]["field_recall"] == 1.0
    assert scored["field_judgements"][0]["unit_valid"]
