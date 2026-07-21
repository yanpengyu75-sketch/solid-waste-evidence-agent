from __future__ import annotations

from solid_waste_lci_agent.corpus_discovery import (
    build_fulltext_requests,
    build_discovery_outputs,
    classify_waste,
    merge_records,
    relevance_score,
    screening_decision,
)


def fixture(
    paper_id: str,
    *,
    score: int = 10,
    pdf_url: str = "",
    queries: str = "q1",
) -> dict:
    return {
        "openalex_id": f"https://openalex.org/{paper_id}",
        "paper_id": paper_id,
        "doi": f"10.1/{paper_id}",
        "title": paper_id,
        "journal": "Journal",
        "year": 2025,
        "publication_date": "2025-01-01",
        "waste_class": "fly_ash",
        "relevance_score": score,
        "screening_reasons": "",
        "cited_by_count": 0,
        "is_oa": bool(pdf_url),
        "oa_status": "gold" if pdf_url else "closed",
        "pdf_url": pdf_url,
        "landing_url": "",
        "has_abstract": True,
        "abstract": "",
        "author_group_seed": "",
        "matched_queries": queries,
        "screening_status": "candidate" if score >= 9 else "backup",
        "screening_exclusions": "",
    }


def test_relevance_score_rewards_experimental_waste_concrete() -> None:
    score, reasons = relevance_score(
        "Steel slag concrete compressive strength",
        "Experimental mix replacement and curing at 28 days.",
    )
    assert score >= 11
    assert "solid_waste_input" in reasons
    assert "strength_outcome" in reasons


def test_review_title_is_excluded() -> None:
    score, reasons = relevance_score(
        "A review of fly ash concrete compressive strength",
        "Review of waste replacement.",
    )
    assert score < 9
    assert "review_or_bibliometric" in reasons


def test_prediction_only_title_is_not_primary_experimental_candidate() -> None:
    score, reasons = relevance_score(
        "Machine learning prediction of fly ash concrete compressive strength",
        "A published dataset contains mix proportions and curing ages.",
    )
    assert score < 9
    assert "prediction_only_risk" in reasons


def test_screening_excludes_lca_and_structural_component_studies() -> None:
    assert screening_decision(
        "Life cycle assessment of recycled concrete",
        "Compressive strength and mixture proportions are discussed.",
    )[0] == "excluded_by_rule"
    assert screening_decision(
        "Axial performance of waste concrete columns",
        "Experimental compressive strength and curing results.",
    )[0] == "excluded_by_rule"


def test_screening_requires_explicit_compressive_strength() -> None:
    status, reasons = screening_decision(
        "Waste glass cementitious composite",
        "Experimental mixture replacement and flexural behaviour.",
    )
    assert status == "backup"
    assert "compressive_strength_not_explicit" in reasons


def test_waste_classification() -> None:
    assert classify_waste("Concrete containing red mud") == "red_mud"
    assert classify_waste("Coal gangue mortar") == "coal_gangue"


def test_merge_records_deduplicates_doi_and_keeps_queries() -> None:
    first = fixture("a", score=9, queries="q1")
    second = fixture("a", score=11, queries="q2")
    merged = merge_records([first, second])
    assert len(merged) == 1
    assert merged[0]["relevance_score"] == 11
    assert set(merged[0]["matched_queries"].split("|")) == {"q1", "q2"}


def test_build_outputs_separates_open_and_manual_fulltext() -> None:
    records = [
        fixture("a", pdf_url="https://example.org/a.pdf"),
        fixture("b"),
        fixture("c", score=5),
    ]
    outputs = build_discovery_outputs(records, {"q": 3}, target=2)
    assert len(outputs["selected"]) == 2
    assert [row["paper_id"] for row in outputs["oa_queue"]] == ["a"]
    assert [row["paper_id"] for row in outputs["manual_queue"]] == ["b"]


def test_fulltext_request_is_explicitly_unread_and_not_proven_paywall() -> None:
    record = fixture("a", score=12)
    record["journal"] = "Cement and Concrete Research"
    record["year"] = 2025
    record["title"] = "Experimental waste concrete"
    requests = build_fulltext_requests(
        [record],
        retrieved_at="2026-07-14T00:00:00+00:00",
    )
    assert requests[0]["priority"] == "P1"
    assert requests[0]["read_status"] == "not_read"
    assert (
        requests[0]["access_classification"]
        == "no_open_pdf_found_in_openalex"
    )
