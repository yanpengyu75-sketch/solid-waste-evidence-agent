from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from solid_waste_lci_agent.decision_human_reference import (
    load_human_reference_rows,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v2.json"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    expected = int(config["expected_item_count"])
    manifest_path = ROOT / config["agent_input_manifest"]
    with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    workbook_path = ROOT / config["human_reference_workbook"]
    references = load_human_reference_rows(workbook_path)
    method_audit = _json(ROOT / config["method_batch_audit"])
    provisional = _json(ROOT / config["machine_provisional_evaluation"])
    completed = sum(
        row["annotation_status"] == "已完成" for row in references
    )
    machine_ready = (
        len(manifest) == expected
        and method_audit["paper_count"] == expected
        and provisional["paper_count"] == expected
        and method_audit["technical_exception_count"] == 0
    )
    formal_ready = (
        machine_ready
        and len(references) == expected
        and completed == expected
    )
    human_optional = not bool(
        config.get("human_reference_required_for_agent_completion", True)
    )
    if formal_ready:
        status = "ready_for_formal_human_reference_evaluation"
    elif machine_ready and human_optional:
        status = "machine_run_complete_optional_human_audit_deferred"
    else:
        status = "blocked_pending_machine_execution_or_required_reference"
    report = {
        "audit_id": "decision_validation_readiness_v2_final20",
        "generated_at": config["designed_at"],
        "status": status,
        "expected_item_count": expected,
        "agent_input_count": len(manifest),
        "reference_row_count": len(references),
        "completed_reference_count": completed,
        "remaining_reference_count": expected - completed,
        "method_run_count": method_audit["paper_count"],
        "technical_exception_count": method_audit[
            "technical_exception_count"
        ],
        "machine_provisional_evaluation_count": provisional[
            "paper_count"
        ],
        "agent_input_manifest_sha256": _sha(manifest_path),
        "human_reference_workbook_sha256": _sha(workbook_path),
        "formal_accuracy_claim_allowed": formal_ready,
        "error_acceptance_claim_allowed": formal_ready,
        "risk_coverage_claim_allowed": formal_ready,
        "machine_run_complete": machine_ready,
        "human_reference_role": config.get("human_reference_role"),
        "human_reference_required_for_agent_completion": not human_optional,
        "human_reference_required_for_writing_and_figures": bool(
            config.get(
                "human_reference_required_for_writing_and_figures",
                True,
            )
        ),
        "additional_human_annotation_required_before_writing": int(
            config.get(
                "additional_human_annotation_required_before_writing",
                expected - completed,
            )
        ),
        "agent_and_paper_progress_blocked_by_human_reference": (
            not machine_ready or not human_optional
        ),
        "automatic_results_allowed": [
            "coverage",
            "abstention_and_needs_review_rate",
            "technical_exception_rate",
            "source_quote_verification_rate",
            "method_disagreement",
            "machine_provisional_anchor_agreement_diagnostic_only",
        ],
        "machine_provisional_diagnostics_only": True,
        "optional_command_after_reference_completion": (
            ".venv/bin/python "
            "scripts/run_decision_validation_final_gate_v2.py"
        ),
        "claim_boundary": config["claim_boundary"],
    }
    output = ROOT / config["validation_readiness_audit"]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if machine_ready and (formal_ready or human_optional) else 2


if __name__ == "__main__":
    raise SystemExit(main())
