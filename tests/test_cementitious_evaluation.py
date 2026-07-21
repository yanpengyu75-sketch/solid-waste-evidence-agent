from __future__ import annotations

from solid_waste_lci_agent.cementitious_evaluation import (
    aggregate_extraction_scores,
    score_cementitious_extraction,
)
from solid_waste_lci_agent.ingest import ingest_document
from solid_waste_lci_agent.cementitious_schema import (
    CementitiousPaperExtraction,
)

from test_cementitious_adapter import FakeCementitiousClient


def extraction(document_id: str = "doc") -> CementitiousPaperExtraction:
    raw = FakeCementitiousClient().chat_json_schema(
        "",
        f"DOCUMENT_ID: {document_id}\n",
        {},
    )
    return CementitiousPaperExtraction.model_validate(raw)


def test_identical_extraction_scores_perfectly() -> None:
    gold = extraction()
    prediction = extraction()
    score = score_cementitious_extraction(prediction, gold)
    assert score["field_precision"] == 1
    assert score["field_recall"] == 1
    assert score["field_f1"] == 1
    assert score["canonical_numeric_mae"] == 0
    aggregate = aggregate_extraction_scores([score])
    assert aggregate["micro_field_f1"] == 1


def test_unsupported_reported_value_increases_false_positive() -> None:
    gold = extraction()
    prediction = extraction()
    prediction.records[0].fields[0].status = "reported"
    prediction.records[0].fields[0].value = 0.5
    prediction.records[0].fields[0].unit = "ratio"
    score = score_cementitious_extraction(prediction, gold)
    assert score["field_false_positive"] == 1
    assert score["unsupported_value_rate"] > 0


def test_record_matching_does_not_require_equal_record_id(tmp_path) -> None:
    gold = extraction()
    prediction = extraction()
    prediction.records[0].record_id = "model_generated_mix_1"
    source = tmp_path / "paper.txt"
    source.write_text(
        "Mix M0 contained 400 kg/m3 cement, 200 kg/m3 water "
        "and 1800 kg/m3 aggregate.\n"
        "After 28 days, Mix M0 reached 42 MPa.",
        encoding="utf-8",
    )
    score = score_cementitious_extraction(
        prediction,
        gold,
        document=ingest_document(source),
    )
    assert score["matched_records"] == 1
    assert score["record_coverage"] == 1
    assert not score["record_matches"][0]["record_id_equal"]
    assert score["same_span_agreement_rate"] == 1
    assert score["quote_overlap_agreement_rate"] == 1
    assert score["prediction_quote_source_verification_rate"] == 1
    assert score["claim_support_accuracy"] is None


def test_canonical_units_are_converted_before_numeric_error() -> None:
    gold = extraction()
    prediction = extraction()
    observation = prediction.records[0].strength_observations[0]
    observation.compressive_strength_mpa.value = 0.042
    observation.compressive_strength_mpa.unit = "GPa"
    score = score_cementitious_extraction(prediction, gold)
    assert score["canonical_numeric_mae"] == 0
    assert score["incomparable_numeric_pairs"] == 0


def test_incomparable_numeric_units_are_not_in_mae() -> None:
    gold = extraction()
    prediction = extraction()
    prediction.records[0].components[0].unit = "kg/batch"
    score = score_cementitious_extraction(prediction, gold)
    assert score["incomparable_numeric_pairs"] == 1
    assert score["error_acceptance_rate"] > 0


def test_strength_age_matching_canonicalizes_four_weeks_to_28_days() -> None:
    gold = extraction()
    prediction = extraction()
    age = prediction.records[0].strength_observations[0].age_days
    age.value = 4
    age.unit = "weeks"
    score = score_cementitious_extraction(prediction, gold)
    assert score["field_false_negative"] == 0
    assert score["field_false_positive"] == 0
    assert score["field_f1"] == 1


def test_field_coverage_excludes_unsupported_false_positives() -> None:
    gold = extraction()
    prediction = extraction()
    prediction.records[0].fields[0].status = "reported"
    prediction.records[0].fields[0].value = 0.5
    prediction.records[0].fields[0].unit = "ratio"
    score = score_cementitious_extraction(prediction, gold)
    assert score["unsupported_accepted_fields"] == 1
    assert score["field_coverage"] == 1
    assert score["field_coverage"] <= 1
