from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVALUATION_DIR = (
    ROOT
    / "data/corpus/discovery/open_world_tasks"
    / "thermochemical_product_yield_external_challenge_v1"
)


def test_external_challenge_was_frozen_before_retrieval_and_runs() -> None:
    audit = json.loads(
        (EVALUATION_DIR / "freeze_audit.json").read_text(
            encoding="utf-8"
        )
    )
    assert audit["freeze_valid"] is True
    assert audit["fulltexts_read_before_freeze"] == 0
    assert audit["agent_runs_before_freeze"] == 0
    assert audit["doi_overlap_with_development"] == []
    assert audit["author_overlap_with_development"] == {}
    assert audit["selected_paper_count"] == 5
    assert audit["evaluation_formal_freeze_status"] == (
        "frozen_for_evaluation"
    )


def test_external_challenge_cannot_be_used_for_cross_task_claim() -> None:
    with (EVALUATION_DIR / "evaluation_manifest.csv").open(
        encoding="utf-8",
        newline="",
    ) as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 5
    assert all(row["used_for_tuning"] == "False" for row in rows)
    assert all(
        row["eligible_for_open_world_cross_task_claim"] == "False"
        for row in rows
    )
    assert all(row["read_status"] == "not_read" for row in rows)
    assert all(row["agent_run_status"] == "not_run" for row in rows)


def test_replacement_challenge_excludes_prior_evaluation_papers() -> None:
    replacement_dir = (
        ROOT
        / "data/corpus/discovery/open_world_tasks"
        / "thermochemical_product_yield_external_challenge_v2"
    )
    audit = json.loads(
        (replacement_dir / "freeze_audit.json").read_text(
            encoding="utf-8"
        )
    )
    assert audit["freeze_valid"] is True
    assert audit["selected_paper_count"] == 3
    assert audit["doi_overlap_with_development"] == []
    assert audit["doi_overlap_with_prior_evaluations"] == []
    assert audit["fulltexts_read_before_freeze"] == 0
    assert audit["agent_runs_before_freeze"] == 0


def test_retrieval_never_mutates_frozen_manifests_and_v1_is_adaptation() -> None:
    for version in ("v1", "v2"):
        evaluation_id = (
            "thermochemical_product_yield_external_challenge_" + version
        )
        directory = (
            ROOT
            / "data/corpus/discovery/open_world_tasks"
            / evaluation_id
        )
        retrieval = json.loads(
            (directory / "retrieval_audit.json").read_text(
                encoding="utf-8"
            )
        )
        assert retrieval["frozen_manifest_unchanged"] is True
        assert retrieval["used_for_tuning"] is False
    adaptation = json.loads(
        (
            ROOT
            / "data/corpus/discovery/open_world_tasks"
            / "thermochemical_product_yield_external_challenge_v1"
            / "adaptation_audit.json"
        ).read_text(encoding="utf-8")
    )
    assert adaptation["formal_unseen_claim_allowed"] is False
    assert adaptation["generic_fix_commit"] == "bfcb3c1"


def test_v2_user_import_preserves_frozen_artifacts() -> None:
    replacement_dir = (
        ROOT
        / "data/corpus/discovery/open_world_tasks"
        / "thermochemical_product_yield_external_challenge_v2"
    )
    audit = json.loads(
        (replacement_dir / "user_pdf_import_audit.json").read_text(
            encoding="utf-8"
        )
    )
    assert audit["expected_paper_count"] == 3
    assert audit["verified_pdf_count"] == 3
    assert audit["all_expected_pdfs_verified"] is True
    assert audit["frozen_manifest_unchanged"] is True
    assert audit["frozen_compiled_task_unchanged"] is True
    assert audit["used_for_tuning"] is False


def test_v2_frozen_run_audit_preserves_claim_boundaries() -> None:
    replacement_dir = (
        ROOT
        / "data/corpus/discovery/open_world_tasks"
        / "thermochemical_product_yield_external_challenge_v2"
    )
    audit = json.loads(
        (replacement_dir / "external_challenge_run_audit.json").read_text(
            encoding="utf-8"
        )
    )
    assert audit["all_expected_runs_present"] is True
    assert audit["all_run_schema_hashes_match"] is True
    assert audit["all_run_documents_match_verified_imports"] is True
    assert audit["frozen_execution_valid"] is True
    assert audit["formal_extraction_accuracy_claim_allowed"] is False
    assert audit["expected_evaluation_papers"] == 3
    assert audit["present_run_count"] == 3
    assert audit["extracted_record_count"] == 6
    assert audit["model_ready_row_count"] == 1
    assert audit["status_counts"] == {
        "abstained": 2,
        "needs_review": 1,
    }
