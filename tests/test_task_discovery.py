from __future__ import annotations

from pathlib import Path

from solid_waste_lci_agent.task_compiler import load_task_spec
from solid_waste_lci_agent.task_discovery import (
    build_task_availability_audit,
    build_task_queries,
    canonical_crossref_task_record,
    canonical_task_record,
    score_task_record,
)


ROOT = Path(__file__).resolve().parents[1]


def metal_spec():
    return load_task_spec(
        ROOT / "configs/task_specs/metal_recovery_yield_v1.json"
    )


def test_queries_are_generated_from_task_not_process_plugin() -> None:
    queries = build_task_queries(metal_spec())
    assert any("metal recovery yield" in query for query in queries)
    assert any("leaching" in query for query in queries)
    assert len(queries) == len(set(query.casefold() for query in queries))


def test_high_priority_record_requires_target_domain_and_waste_signals() -> None:
    score, status, reasons = score_task_record(
        metal_spec(),
        title="Experimental recovery of copper from industrial slag",
        abstract=(
            "Acid leaching temperature and time were varied, and the metal "
            "recovery yield was measured for each batch."
        ),
    )
    assert score >= 10
    assert status == "high_priority_candidate"
    assert {"target_signal", "domain_term", "solid_waste_signal"}.issubset(
        reasons
    )


def test_review_title_is_not_high_priority() -> None:
    _, status, reasons = score_task_record(
        metal_spec(),
        title="A review of metal recovery from industrial waste",
        abstract="Leaching and recovery yield are summarized.",
    )
    assert status != "high_priority_candidate"
    assert "review_risk" in reasons


def test_canonical_record_preserves_metadata_only_boundaries() -> None:
    row = canonical_task_record(
        metal_spec(),
        {
            "id": "https://openalex.org/W1",
            "display_name": (
                "Experimental recovery of copper from industrial slag"
            ),
            "abstract_inverted_index": {
                "Acid": [0],
                "leaching": [1],
                "recovery": [2],
                "yield": [3],
                "waste": [4],
            },
            "doi": "https://doi.org/10.1/example",
            "publication_year": 2024,
            "publication_date": "2024-01-01",
            "cited_by_count": 5,
            "open_access": {"is_oa": True, "oa_status": "gold"},
            "primary_location": {
                "source": {"display_name": "Test Journal"},
                "pdf_url": "https://example.org/paper.pdf",
            },
            "best_oa_location": {},
            "authorships": [],
        },
        "metal recovery yield waste",
    )
    assert row["formal_inclusion_status"] == "not_assessed"
    assert row["read_status"] == "not_read"
    assert row["pdf_url"].endswith(".pdf")


def test_crossref_fallback_record_preserves_same_boundaries() -> None:
    row = canonical_crossref_task_record(
        metal_spec(),
        {
            "DOI": "10.2/example",
            "title": [
                "Experimental metal recovery from industrial slag"
            ],
            "abstract": (
                "<jats:p>Acid leaching recovery yield was measured.</jats:p>"
            ),
            "container-title": ["Test Journal"],
            "published-online": {"date-parts": [[2025, 2, 3]]},
            "is-referenced-by-count": 2,
            "URL": "https://doi.org/10.2/example",
            "link": [
                {
                    "URL": "https://example.org/paper.pdf",
                    "content-type": "application/pdf",
                }
            ],
            "author": [{"given": "A", "family": "Researcher"}],
        },
        "metal recovery",
    )
    assert row["formal_inclusion_status"] == "not_assessed"
    assert row["read_status"] == "not_read"
    assert row["publication_date"] == "2025-02-03"
    assert row["is_oa"]


def test_availability_audit_cannot_freeze_task() -> None:
    records = [
        {
            "candidate_status": "high_priority_candidate",
            "pdf_url": "x",
            "has_abstract": True,
        }
    ]
    audit = build_task_availability_audit(
        metal_spec(), records, {"query": 1}, {}
    )
    assert not audit["formal_task_freeze_allowed"]
    assert audit["blocking_reasons"]


def test_partial_query_errors_are_explicitly_blocking() -> None:
    audit = build_task_availability_audit(
        metal_spec(),
        [],
        {},
        {"failed query": "HTTPError: 429"},
    )
    assert audit["query_completion"] == "partial_with_errors"
    assert "failed query" in audit["query_errors"]
    assert any(
        "metadata queries failed" in reason
        for reason in audit["blocking_reasons"]
    )
