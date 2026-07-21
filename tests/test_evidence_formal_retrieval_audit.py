from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scripts.top_up_evidence_formal_retrieval import (
    validate_existing_prefix,
)


ROOT = Path(__file__).resolve().parents[1]


def test_existing_topup_must_be_frozen_reserve_prefix() -> None:
    reserve = [
        {"paper_id": "a"},
        {"paper_id": "b"},
        {"paper_id": "c"},
    ]
    validate_existing_prefix(
        reserve,
        [{"paper_id": "a"}, {"paper_id": "b"}],
    )
    with pytest.raises(ValueError, match="not a prefix"):
        validate_existing_prefix(
            reserve,
            [{"paper_id": "a"}, {"paper_id": "c"}],
        )


def test_repository_formal_retrieval_reaches_parseable_target() -> None:
    audit = json.loads(
        (
            ROOT
            / "results/evidence_readiness_v3/formal_retrieval_audit.json"
        ).read_text(encoding="utf-8")
    )
    with (
        ROOT
        / "data/corpus/evidence_readiness_v3/formal_verified_manifest.csv"
    ).open(encoding="utf-8-sig", newline="") as stream:
        verified = list(csv.DictReader(stream))
    assert audit["formal_manifest_hash_unchanged"] is True
    assert audit["reserve_manifest_hash_unchanged"] is True
    assert audit["topup_is_frozen_reserve_prefix"] is True
    assert audit["primary_attempted"] == 166
    assert audit["reserve_attempted"] == 23
    assert audit["verified_pdf"] == 101
    assert audit["verified_and_parsed"] == 101
    assert audit["parse_failure_count"] == 0
    assert audit["eligible_for_agent_execution"] is True
    assert audit["error_count"] == 0
    assert len(verified) == 101
    assert all(row["used_for_tuning"] == "False" for row in verified)
