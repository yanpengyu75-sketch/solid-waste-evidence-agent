from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.decision_human_reference import (
    load_human_reference_rows,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v2.json"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_final20_manifest_is_exactly_20_and_reference_hidden() -> None:
    config = _json(CONFIG)
    with (ROOT / config["agent_input_manifest"]).open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == config["expected_item_count"] == 20
    assert len({row["paper_id"] for row in rows}) == 20
    forbidden = set(config["input_manifest_forbidden_fields"])
    assert not (forbidden & set(rows[0]))
    assert all(
        row["machine_provisional_reference_not_gold"] == "True"
        for row in rows
    )


def test_final20_question_packets_are_completed_and_cross_process() -> None:
    config = _json(CONFIG)
    audit = _json(ROOT / config["question_batch_audit"])
    assert audit["paper_count"] == 20
    assert audit["status_counts"] == {"completed": 20}
    assert audit["process_family_count"] == 6
    assert audit["reference_answer_inspected_for_selection"] is False
    assert {
        row["selection_group"] for row in audit["papers"]
    } == {
        "initial_completed",
        "supplement_completed",
        "twentieth_candidate_v2",
    }


def test_final20_methods_finished_but_formal_claims_remain_blocked() -> None:
    config = _json(CONFIG)
    batch = _json(ROOT / config["method_batch_audit"])
    provisional = _json(ROOT / config["machine_provisional_evaluation"])
    assert batch["paper_count"] == 20
    assert batch["technical_exception_count"] == 0
    assert provisional["paper_count"] == 20
    assert provisional["formal_accuracy_claim_allowed"] is False
    assert provisional["method_superiority_claim_allowed"] is False


def test_final20_reference_workbook_is_optional_and_unfilled() -> None:
    config = _json(CONFIG)
    assert config["human_reference_role"] == "optional_claim_upgrade_only"
    assert config["human_reference_required_for_agent_completion"] is False
    assert (
        config["human_reference_required_for_writing_and_figures"] is False
    )
    assert config["additional_human_annotation_required_before_writing"] == 0
    rows = load_human_reference_rows(
        ROOT / config["human_reference_workbook"]
    )
    assert len(rows) == 20
    assert all(row["annotation_status"] == "未开始" for row in rows)
    assert {row["paper_id"] for row in rows} == {
        row["paper_id"]
        for row in csv.DictReader(
            (ROOT / config["agent_input_manifest"]).open(
                encoding="utf-8-sig",
                newline="",
            )
        )
    }


def test_final20_readiness_does_not_block_on_optional_reference() -> None:
    config = _json(CONFIG)
    report = _json(ROOT / config["validation_readiness_audit"])
    assert (
        report["status"]
        == "machine_run_complete_optional_human_audit_deferred"
    )
    assert report["machine_run_complete"] is True
    assert report["technical_exception_count"] == 0
    assert (
        report["agent_and_paper_progress_blocked_by_human_reference"]
        is False
    )
    assert report["additional_human_annotation_required_before_writing"] == 0
    assert report["formal_accuracy_claim_allowed"] is False
