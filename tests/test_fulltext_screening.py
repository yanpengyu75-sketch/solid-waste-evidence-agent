from __future__ import annotations

from pathlib import Path

from solid_waste_lci_agent.fulltext_screening import screen_fulltext


def test_screen_fulltext_detects_complete_cementitious_record(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "Experimental concrete containing copper slag waste.\n"
        "[PAGE 2]\n"
        "Table 2 Mix proportions in kg/m3. Copper slag replacement "
        "percentage was 20%. The water/cement ratio was 0.45.\n"
        "[PAGE 3]\n"
        "Cube specimens were cured for 28 days at room temperature. "
        "The 28-day compressive strength was 42 MPa according to "
        "BS EN 12390-3.\n",
        encoding="utf-8",
    )
    screen = screen_fulltext(
        source,
        metadata={
            "paper_id": "fixture",
            "doi": "10.0000/fixture",
            "title": "Copper slag concrete experiment",
        },
    )
    assert screen.screening_decision == "include_candidate"
    assert screen.extraction_readiness == "ready_for_record_extraction"
    assert screen.core_field_coverage == screen.core_field_total
    evidence = {item.field: item for item in screen.evidence}
    assert evidence["mixture_composition"].page == 2
    assert evidence["compressive_strength_28d"].page == 3


def test_screen_fulltext_excludes_prediction_only_paper(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nA dataset contains concrete compressive strength.\n",
        encoding="utf-8",
    )
    screen = screen_fulltext(
        source,
        metadata={
            "paper_id": "fixture",
            "title": (
                "Ensemble learning regression for estimating unconfined "
                "compressive strength of cemented paste backfill"
            ),
        },
    )
    assert screen.screening_decision == "exclude_candidate"
    assert screen.exclusion_reason == "secondary_prediction_only"


def test_prediction_language_in_body_requires_review_not_exclusion(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nExperimental slag concrete mixtures and "
        "28-day compressive strength. A machine learning model was also "
        "discussed.\n"
        "[PAGE 2]\nMix proportions in kg/m3 and curing for 28 days. "
        "The water/binder ratio was 0.40.\n",
        encoding="utf-8",
    )
    screen = screen_fulltext(
        source,
        metadata={
            "paper_id": "fixture",
            "title": "Experimental properties of slag concrete",
        },
    )
    assert screen.screening_decision == "needs_review"
    assert screen.exclusion_reason == "prediction_language_outside_title"
