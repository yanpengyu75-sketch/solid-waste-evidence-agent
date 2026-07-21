from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

try:
    from scripts.audit_formal_reference_progress import (
        OUTPUT as PROGRESS_OUTPUT,
        main as audit_progress,
    )
    from scripts.evaluate_completed_formal_reference import (
        CONFIG,
        OUTPUT as EVALUATION_OUTPUT,
        ROOT,
        _json,
        main as evaluate_reference,
    )
except ModuleNotFoundError:
    from audit_formal_reference_progress import (
        OUTPUT as PROGRESS_OUTPUT,
        main as audit_progress,
    )
    from evaluate_completed_formal_reference import (
        CONFIG,
        OUTPUT as EVALUATION_OUTPUT,
        ROOT,
        _json,
        main as evaluate_reference,
    )


OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_final_gate.json"
)
SUBSET_REFREEZE = (
    ROOT
    / "results/evidence_readiness_v3"
    / "reference_subset_refreeze_audit.json"
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _commit() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()


def _working_tree_dirty() -> bool:
    return bool(
        subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            text=True,
        ).strip()
    )


def main() -> int:
    audit_progress()
    progress = _json(PROGRESS_OUTPUT)
    config = _json(CONFIG)
    selection = _json(ROOT / config["reference_selection_manifest"])
    subset_refreeze = _json(SUBSET_REFREEZE)
    workbook = ROOT / config["working_workbook"]
    selection_manifest = ROOT / config["reference_selection_manifest"]
    metric_freeze = (
        ROOT
        / "results/evidence_readiness_v3"
        / "formal_reference_evaluation_code_freeze_audit.json"
    )

    repository_head = _commit()
    working_tree_dirty = _working_tree_dirty()
    gate: dict[str, Any] = {
        "gate_id": "formal_reference_final_gate_v1",
        "generated_at": "2026-07-20",
        "repository_head_commit_at_run": repository_head,
        "working_tree_dirty_at_run": working_tree_dirty,
        "evaluation_code_commit": (
            None if working_tree_dirty else repository_head
        ),
        "reference_selection_id": selection["selection_id"],
        "evaluation_design": selection["evaluation_design"],
        "reference_selection_manifest": str(
            selection_manifest.relative_to(ROOT)
        ),
        "reference_selection_manifest_sha256": _sha(selection_manifest),
        "reference_subset_refreeze_audit": str(
            SUBSET_REFREEZE.relative_to(ROOT)
        ),
        "reference_subset_refreeze_audit_sha256": _sha(SUBSET_REFREEZE),
        "reference_subset_refreeze_status": subset_refreeze["status"],
        "reference_workbook": str(workbook.relative_to(ROOT)),
        "reference_workbook_sha256": _sha(workbook),
        "progress_audit": str(PROGRESS_OUTPUT.relative_to(ROOT)),
        "progress_audit_sha256": _sha(PROGRESS_OUTPUT),
        "metric_freeze_audit": str(metric_freeze.relative_to(ROOT)),
        "metric_freeze_audit_sha256": _sha(metric_freeze),
        "completed_reference_rows": progress[
            "completed_reference_rows"
        ],
        "expected_reference_rows": progress[
            "expected_reference_rows"
        ],
        "remaining_reference_rows": progress[
            "remaining_reference_rows"
        ],
        "reference_warnings": progress["warnings"],
        "formal_reference_freeze_valid": progress[
            "formal_reference_freeze_valid"
        ],
        "evaluation_metrics_generated": False,
        "descriptive_accuracy_claim_allowed": False,
        "descriptive_error_acceptance_claim_allowed": False,
        "descriptive_risk_coverage_claim_allowed": False,
        "formal_metrics_generated": False,
        "formal_accuracy_claim_allowed": False,
        "formal_accuracy_superiority_claim_allowed": False,
        "formal_error_acceptance_claim_allowed": False,
        "formal_risk_coverage_claim_allowed": False,
    }
    if (
        not progress["formal_reference_freeze_valid"]
        or subset_refreeze.get("status")
        != "valid_exploratory_post_checkpoint_refreeze"
    ):
        gate.update(
            {
                "status": "blocked_pending_complete_reference",
                "blocking_condition": (
                    "Every paper in the frozen 20-reference exploratory "
                    "subset must be independently completed before metrics "
                    "are generated, and the post-checkpoint refreeze audit "
                    "must pass."
                ),
                "claim_boundary": (
                    "The gate records a partial checkpoint only. It does not "
                    "promote normalized diagnostic rates to formal results."
                ),
            }
        )
        OUTPUT.write_text(
            json.dumps(gate, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(gate, ensure_ascii=False, indent=2))
        return 2

    evaluation_status = evaluate_reference()
    if evaluation_status != 0 or not EVALUATION_OUTPUT.exists():
        gate.update(
            {
                "status": "blocked_formal_evaluation_failed",
                "blocking_condition": (
                    "The complete reference passed the workbook gate, but "
                    "the frozen evaluator did not produce a complete result."
                ),
            }
        )
        OUTPUT.write_text(
            json.dumps(gate, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(gate, ensure_ascii=False, indent=2))
        return 2

    evaluation = _json(EVALUATION_OUTPUT)
    complete = evaluation.get("status") == "complete"
    selective_complete = bool(
        complete
        and evaluation.get("selective_readiness", {}).get("status")
        == "complete"
    )
    gate.update(
        {
            "status": (
                "frozen_exploratory_evaluation_complete"
                if complete
                else "blocked_formal_evaluation_needs_review"
            ),
            "evaluation_metrics_generated": complete,
            "descriptive_accuracy_claim_allowed": complete,
            "descriptive_error_acceptance_claim_allowed": complete,
            "descriptive_risk_coverage_claim_allowed": selective_complete,
            "formal_metrics_generated": False,
            "formal_accuracy_claim_allowed": False,
            "formal_accuracy_superiority_claim_allowed": False,
            "formal_error_acceptance_claim_allowed": False,
            "formal_risk_coverage_claim_allowed": False,
            "formal_evaluation_output": str(
                EVALUATION_OUTPUT.relative_to(ROOT)
            ),
            "formal_evaluation_output_sha256": _sha(EVALUATION_OUTPUT),
            "claim_boundary": (
                "The frozen 20-paper post-checkpoint subset supports "
                "descriptive accuracy, error-acceptance and selective-risk "
                "reporting only. The 33-paper machine execution remains an "
                "execution and reproducibility result; this evaluation does "
                "not support confirmatory superiority or universal "
                "generalization."
            ),
        }
    )
    OUTPUT.write_text(
        json.dumps(gate, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(gate, ensure_ascii=False, indent=2))
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
