from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_formal_question_construction_was_frozen_before_run() -> None:
    audit = json.loads(
        (
            ROOT
            / "results/evidence_readiness_v3"
            / "formal_question_construction_freeze_audit.json"
        ).read_text(encoding="utf-8")
    )
    assert audit["source_manifest_rows"] == 101
    assert audit["process_family_count"] == 6
    assert audit["formal_development_paper_id_overlap"] == []
    assert audit["formal_development_doi_overlap"] == []
    assert audit["all_sources_not_used_for_tuning"] is True
    assert audit["all_sources_pending_anchor_precheck"] is True
    assert audit["formal_outputs_absent_before_run"] is True
    assert all(
        row["matches_frozen_commit"]
        for row in [
            *audit["agent_core_files"],
            *audit["question_builder_files"],
        ]
    )
    assert audit["freeze_valid"] is True
