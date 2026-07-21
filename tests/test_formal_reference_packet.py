from __future__ import annotations

import json

from scripts.build_formal_single_expert_reference_packet import (
    REFERENCE_FIELDS,
    build_reference_rows,
)
from scripts.evaluate_completed_formal_reference import _workbook_rows
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_reference_rows_contain_no_machine_answers() -> None:
    rows = build_reference_rows(
        [
            {
                "paper_id": "p1",
                "process_family": "thermochemical_conversion",
                "doi": "10.1/example",
                "title": "Example",
                "scientific_question": "What yield was obtained?",
                "source_path": "paper.pdf",
                "source_sha256": "abc",
            }
        ]
    )
    assert len(rows) == 1
    assert rows[0]["reference_values_json"] == ""
    assert rows[0]["reference_quote"] == ""
    assert rows[0]["annotation_status"] == "not_started"
    assert rows[0]["completed"] == "no"
    fields = set(REFERENCE_FIELDS)
    assert "agent_status" not in fields
    assert "agent_values" not in fields
    assert "provisional_anchor" not in fields


def test_reference_scope_is_one_question_not_full_process_schema() -> None:
    assert "scientific_question" in REFERENCE_FIELDS
    assert "reference_reconstruction_state" in REFERENCE_FIELDS
    assert "xrf_composition" not in REFERENCE_FIELDS
    assert "process_inventory" not in REFERENCE_FIELDS


def test_reference_evaluator_is_pre_gold_and_does_not_read_provisional_anchor() -> None:
    source = (
        ROOT / "scripts/evaluate_completed_formal_reference.py"
    ).read_text(encoding="utf-8").casefold()
    assert "formal_question_packets" not in source
    assert "provisional" not in source
    assert "anchor_path" not in source


def test_chinese_working_workbook_maps_to_frozen_internal_fields() -> None:
    config = json.loads(
        (
            ROOT
            / "configs/evidence_readiness_single_expert_reference_v1.json"
        ).read_text(encoding="utf-8")
    )
    rows = _workbook_rows(
        ROOT / config["working_workbook"],
        config,
    )
    assert len(rows) == 33
    assert list(rows[0]) == REFERENCE_FIELDS
    for row in rows:
        if str(row["reference_answerability"]).strip():
            assert row["annotation_status"] == "completed"
            assert row["completed"] == "yes"
        else:
            assert row["annotation_status"] == "not_started"
            assert row["completed"] == "no"
            assert row["reference_values_json"] == ""
            assert row["reference_quote"] == ""


def test_chinese_localization_keeps_metric_parameters_unchanged() -> None:
    config = json.loads(
        (
            ROOT
            / "configs/evidence_readiness_single_expert_reference_v1.json"
        ).read_text(encoding="utf-8")
    )
    assert config["reference_sheet"] == "中文标注"
    assert config["primary_numeric_relative_tolerance"] == 0.01
    assert config["numeric_sensitivity_relative_tolerance"] == 0.05
    assert config["baseline_acceptance_mapping"] == {
        "answered": "reconstructible",
        "needs_review": "not_quantitatively_assessable",
        "abstained": "not_quantitatively_assessable",
    }
    assert config["localization_scope"].startswith(
        "UI/input localization only"
    )


def test_exploratory_reference_selection_is_a_disjoint_20_row_subset() -> None:
    config = json.loads(
        (
            ROOT
            / "configs/evidence_readiness_single_expert_reference_v1.json"
        ).read_text(encoding="utf-8")
    )
    selection = json.loads(
        (
            ROOT / config["reference_selection_manifest"]
        ).read_text(encoding="utf-8")
    )
    selected = selection["selected_paper_ids"]
    reserve = selection["reserve_paper_ids"]
    assert selection["evaluation_design"] == (
        "post_checkpoint_exploratory_fixed_subset"
    )
    assert len(selected) == 20
    assert len(reserve) == 13
    assert not set(selected) & set(reserve)
    assert set(selected) | set(reserve) == {
        row["paper_id"]
        for row in json.loads(
            (
                ROOT / config["packet_json"]
            ).read_text(encoding="utf-8")
        )["rows"]
    }
