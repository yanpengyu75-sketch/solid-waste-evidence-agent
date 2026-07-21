from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.freeze_evidence_formal_retrieval import build_freeze


ROOT = Path(__file__).resolve().parents[1]


def _row(
    paper_id: str,
    *,
    family: str,
    year: int,
    history: str = "not_found_in_repository_history",
    triage: str = "include_candidate",
    oa_status: str = "gold",
) -> dict[str, str]:
    return {
        "candidate_id": paper_id,
        "doi": f"10.1/{paper_id}",
        "title": paper_id,
        "process_family": family,
        "publication_year": str(year),
        "journal": "Journal",
        "publisher_pdf_url": f"https://example.org/{paper_id}.pdf",
        "oa_url": "",
        "oa_status": oa_status,
        "machine_triage_status": triage,
        "repository_history_status": history,
    }


def test_formal_freeze_excludes_history_and_development() -> None:
    config = {
        "freeze_id": "test",
        "designed_at": "2026-07-16",
        "selection_seed": "seed",
        "verified_fulltext_target": 2,
        "primary_retrieval_attempts": 2,
        "target_margin_of_error": 0.08,
        "primary_family_quotas": {"a": 1, "b": 1},
        "claim_boundary": "test",
    }
    rows = [
        _row("a-development", family="a", year=2025),
        _row(
            "a-history",
            family="a",
            year=2024,
            history="known_in_repository_history",
        ),
        _row("a-primary", family="a", year=2023),
        _row("a-reserve", family="a", year=2022),
        _row("b-primary", family="b", year=2025),
        _row("b-reserve", family="b", year=2024),
        _row(
            "b-closed",
            family="b",
            year=2023,
            oa_status="closed",
        ),
    ]
    primary, reserve, audit = build_freeze(
        config,
        rows,
        development_paper_ids={"a-development"},
        development_dois={"10.1/a-development"},
    )
    assert audit["freeze_valid"] is True
    assert len(primary) == 2
    assert len(reserve) == 2
    assert {row["paper_id"] for row in primary} == {
        "a-primary",
        "b-primary",
    }
    assert Counter(row["process_family"] for row in primary) == {
        "a": 1,
        "b": 1,
    }
    assert audit["exclusion_counts"] == {
        "development_manifest_overlap": 1,
        "known_in_repository_history": 1,
        "oa_status_closed": 1,
    }
    assert all(row["used_for_tuning"] is False for row in primary)
    assert all(row["sealed_before_retrieval"] is True for row in primary)


def test_formal_freeze_fails_when_a_stratum_is_too_small() -> None:
    config = {
        "freeze_id": "test",
        "designed_at": "2026-07-16",
        "selection_seed": "seed",
        "verified_fulltext_target": 2,
        "primary_retrieval_attempts": 2,
        "target_margin_of_error": 0.08,
        "primary_family_quotas": {"a": 1, "b": 1},
        "claim_boundary": "test",
    }
    primary, reserve, audit = build_freeze(
        config,
        [_row("a-only", family="a", year=2025)],
        development_paper_ids=set(),
        development_dois=set(),
    )
    assert len(primary) == 1
    assert reserve == []
    assert audit["freeze_valid"] is False
    assert audit["missing_process_families"] == ["b"]
    assert audit["insufficient_family_quotas"]["b"] == {
        "available": 0,
        "required": 1,
    }


def test_repository_formal_freeze_artifacts_match_recorded_hashes() -> None:
    audit_path = (
        ROOT / "results/evidence_readiness_v3/formal_freeze_audit.json"
    )
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    manifest = ROOT / audit["formal_manifest_path"]
    reserve = ROOT / audit["reserve_manifest_path"]
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        manifest_rows = list(csv.DictReader(stream))
    with reserve.open(encoding="utf-8-sig", newline="") as stream:
        reserve_rows = list(csv.DictReader(stream))
    assert audit["freeze_valid"] is True
    assert len(manifest_rows) == 166
    assert len(reserve_rows) == 94
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == audit[
        "formal_manifest_sha256"
    ]
    assert hashlib.sha256(reserve.read_bytes()).hexdigest() == audit[
        "reserve_manifest_sha256"
    ]
    assert not (
        {row["paper_id"] for row in manifest_rows}
        & {row["paper_id"] for row in reserve_rows}
    )
