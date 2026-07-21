from __future__ import annotations

import hashlib
from pathlib import Path

from solid_waste_lci_agent.formal_cementitious import (
    audit_formal_candidate_manifest,
    classify_cementitious_failure,
    freeze_formal_candidates,
    merge_role_keys,
)


def _pdf(path: Path, marker: str) -> str:
    content = b"%PDF-1.7\n" + marker.encode() + (b"x" * 11_000) + b"%%EOF"
    path.write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def test_freeze_excludes_prior_roles_by_multiple_keys(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"
    first_hash = _pdf(first, "first")
    second_hash = _pdf(second, "second")
    forbidden = merge_role_keys(
        [
            [
                {
                    "paper_id": "used",
                    "doi": "10.1/used",
                    "source_path": "first.pdf",
                    "sha256": first_hash,
                }
            ]
        ],
        root=tmp_path,
    )
    recovery = [
        {
            "paper_id": "used",
            "doi": "10.1/used",
            "title": "Used",
            "download_verification": "verified_pdf",
            "local_path": "first.pdf",
            "sha256": first_hash,
            "retrieval_method": "direct_pdf_url",
        },
        {
            "paper_id": "fresh",
            "doi": "10.1/fresh",
            "title": "Fresh",
            "download_verification": "verified_pdf",
            "local_path": "second.pdf",
            "sha256": second_hash,
            "retrieval_method": "publisher_fallback",
        },
    ]
    metadata = [
        {
            "paper_id": "fresh",
            "journal": "Journal",
            "year": "2024",
            "waste_class": "fly_ash",
            "author_group_seed": "A|B",
            "relevance_score": "10",
        }
    ]
    rows, report = freeze_formal_candidates(
        recovery,
        metadata,
        root=tmp_path,
        forbidden=forbidden,
        frozen_code_commit="abc123",
        seed=7,
    )
    assert [row["paper_id"] for row in rows] == ["fresh"]
    assert report["selected_candidates"] == 1
    assert report["exclusion_counts"]["forbidden_paper_id"] == 1
    assert rows[0]["may_modify_adapter"] == "false"


def test_formal_candidate_audit_requires_clean_flags_and_ranks(
    tmp_path: Path,
) -> None:
    source = tmp_path / "fresh.pdf"
    digest = _pdf(source, "fresh")
    rows = [
        {
            "selection_rank": "1",
            "paper_id": "fresh",
            "doi": "10.1/fresh",
            "source_path": "fresh.pdf",
            "sha256": digest,
            "used_for_tuning": "false",
            "may_modify_adapter": "false",
            "may_support_claim_before_gold": "false",
            "frozen_before_agent_run": "true",
            "human_inclusion_status": "not_assessed",
        }
    ]
    forbidden = {
        "paper_id": set(),
        "doi": set(),
        "sha256": set(),
        "source_path": set(),
    }
    report = audit_formal_candidate_manifest(
        rows,
        root=tmp_path,
        forbidden=forbidden,
    )
    assert report["status"] == "passed"
    assert report["selection_rank_contiguous"]


def test_failure_classifier_separates_transport_schema_and_timeout() -> None:
    assert classify_cementitious_failure(
        ["RuntimeError: Codex CLI timed out after 240 seconds"]
    ) == "model_timeout"
    assert classify_cementitious_failure(
        ["ValueError: embedded null byte"]
    ) == "transport_embedded_null"
    assert classify_cementitious_failure(
        ["amount float_parsing input_value='35%'"]
    ) == "numeric_schema_validation"
