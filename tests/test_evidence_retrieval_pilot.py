from __future__ import annotations

from scripts.prepare_evidence_retrieval_pilot import prepare_queue


def test_retrieval_pilot_excludes_known_and_closed_candidates() -> None:
    config = {
        "pilot_id": "pilot",
        "role": "retrieval_pilot_development",
        "papers_per_process_family": 1,
        "expected_process_families": 1,
        "expected_papers": 1,
        "claim_boundary": "development only",
    }
    rows = [
        {
            "candidate_id": "known",
            "doi": "10.1/known",
            "title": "Known",
            "process_family": "family",
            "publication_year": "2025",
            "journal": "Journal",
            "publisher_pdf_url": "https://example.org/known.pdf",
            "oa_url": "",
            "oa_status": "gold",
            "machine_triage_status": "include_candidate",
            "repository_history_status": "known_in_repository_history",
        },
        {
            "candidate_id": "closed",
            "doi": "10.1/closed",
            "title": "Closed",
            "process_family": "family",
            "publication_year": "2024",
            "journal": "Journal",
            "publisher_pdf_url": "",
            "oa_url": "https://example.org/closed",
            "oa_status": "closed",
            "machine_triage_status": "include_candidate",
            "repository_history_status": "not_found_in_repository_history",
        },
        {
            "candidate_id": "eligible",
            "doi": "10.1/eligible",
            "title": "Eligible",
            "process_family": "family",
            "publication_year": "2023",
            "journal": "Journal",
            "publisher_pdf_url": "https://example.org/eligible.pdf",
            "oa_url": "",
            "oa_status": "gold",
            "machine_triage_status": "include_candidate",
            "repository_history_status": "not_found_in_repository_history",
        },
    ]
    queue, audit = prepare_queue(config, rows)
    assert [row["paper_id"] for row in queue] == ["eligible"]
    assert audit["freeze_valid"] is True
    assert audit["exclusion_counts"] == {
        "known_in_repository_history": 1,
        "oa_status_closed": 1,
    }
    assert queue[0]["eligible_for_formal_evaluation"] is False
