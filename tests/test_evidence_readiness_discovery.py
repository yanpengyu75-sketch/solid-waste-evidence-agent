from __future__ import annotations

from scripts.discover_evidence_readiness_corpus import (
    DOI_PATTERN,
    _triage,
    _year_round_robin,
)


def test_title_triage_does_not_treat_prediction_as_formal_exclusion() -> None:
    status, reason = _triage(
        "Machine learning prediction with experimental validation",
        exclude_terms=["review"],
        review_terms=["machine learning"],
    )
    assert status == "needs_review"
    assert "machine learning" in reason


def test_review_title_is_excluded_from_candidate_pool() -> None:
    status, reason = _triage(
        "A systematic review of battery recycling",
        exclude_terms=["review", "systematic review"],
        review_terms=["prediction"],
    )
    assert status == "exclude_candidate"
    assert reason.startswith("title_exclusion_term:")


def test_nature_reviews_source_is_excluded() -> None:
    status, reason = _triage(
        "Flash Joule heating for synthesis and upcycling",
        exclude_terms=["review"],
        review_terms=[],
        journal="Nature Reviews Clean Technology",
    )
    assert status == "exclude_candidate"
    assert reason == "review_journal:nature reviews"


def test_year_round_robin_balances_publication_years() -> None:
    rows = [
        {"publication_year": 2026, "id": "a"},
        {"publication_year": 2026, "id": "b"},
        {"publication_year": 2025, "id": "c"},
        {"publication_year": 2024, "id": "d"},
    ]
    selected = _year_round_robin(rows, target=3)
    assert {row["publication_year"] for row in selected} == {
        2024,
        2025,
        2026,
    }


def test_doi_pattern_extracts_versioned_repository_doi() -> None:
    assert DOI_PATTERN.findall(
        '"doi": "10.1038/s41467-024-50595-4"'
    ) == ["10.1038/s41467-024-50595-4"]
