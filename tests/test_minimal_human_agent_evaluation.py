from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "configs/minimal_human_agent_evaluation_v2.json"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_existing_reference_fulfils_required_manual_audit() -> None:
    policy = _json(POLICY)
    evidence = policy["existing_human_evidence"]
    evaluation = _json(ROOT / evidence["evaluation_output"])
    assert evidence["completed_reference_count"] == 20
    assert evaluation["status"] == "complete"
    assert evaluation["reference_count"] == 20
    assert evidence["additional_rows_required_before_writing"] == 0


def test_decision_reference_is_optional_but_accuracy_claims_stay_blocked() -> None:
    policy = _json(POLICY)
    decision = policy["decision_preservation_v2"]
    assert decision["machine_run_status"] == "complete"
    assert decision["human_reference_required_for_agent_completion"] is False
    assert decision["human_reference_required_for_writing_and_figures"] is False
    assert decision["additional_rows_required_before_writing"] == 0
    assert "formal_decision_accuracy" in decision[
        "requires_independent_reference"
    ]
    assert "coverage" in decision["allowed_without_new_human_reference"]


def test_optional_manual_audit_defaults_to_zero_new_rows() -> None:
    policy = _json(POLICY)
    optional = policy["optional_triggered_manual_audit"]
    assert optional["default_new_annotation_count"] == 0
    assert optional["trigger_conditions"]
