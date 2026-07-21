from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/evidence_readiness_single_expert_reference_v1.json"
)
ORIGINAL_FREEZE = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_evaluation_code_freeze_audit.json"
)
PROGRESS = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_progress_audit.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "reference_subset_refreeze_audit.json"
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _head_commit() -> str:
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
    config = _json(CONFIG)
    freeze = _json(ORIGINAL_FREEZE)
    progress = _json(PROGRESS)
    selection_path = ROOT / config["reference_selection_manifest"]
    selection = _json(selection_path)

    frozen_hashes = {
        item["path"]: item["sha256"]
        for item in freeze["evaluation_files"]
    }
    metric_core_paths = [
        "src/solid_waste_lci_agent/formal_reference_evaluation.py",
        "src/solid_waste_lci_agent/selective_validation.py",
    ]
    metric_core = [
        {
            "path": path,
            "pre_annotation_sha256": frozen_hashes[path],
            "current_sha256": _sha(ROOT / path),
            "unchanged": _sha(ROOT / path) == frozen_hashes[path],
        }
        for path in metric_core_paths
    ]
    tolerance_contract_unchanged = bool(
        float(config["primary_numeric_relative_tolerance"]) == 0.01
        and float(config["numeric_sensitivity_relative_tolerance"]) == 0.05
        and config["baseline_acceptance_mapping"]
        == {
            "answered": "reconstructible",
            "needs_review": "not_quantitatively_assessable",
            "abstained": "not_quantitatively_assessable",
        }
    )
    metric_core_unchanged = all(
        item["unchanged"] for item in metric_core
    )
    valid = bool(
        metric_core_unchanged
        and tolerance_contract_unchanged
        and progress.get("formal_reference_freeze_valid") is True
        and progress.get("completed_reference_rows") == 20
        and selection.get("selected_reference_count") == 20
    )
    report = {
        "audit_id": "reference_subset_refreeze_audit_v1",
        "generated_at": "2026-07-20",
        "repository_head_commit": _head_commit(),
        "working_tree_dirty": _working_tree_dirty(),
        "original_pre_annotation_freeze_commit": freeze[
            "evaluation_code_commit"
        ],
        "selection_id": selection["selection_id"],
        "evaluation_design": selection["evaluation_design"],
        "selected_reference_count": selection[
            "selected_reference_count"
        ],
        "reserve_reference_count": selection["reserve_reference_count"],
        "selection_manifest_sha256": _sha(selection_path),
        "pre_annotation_metric_core_unchanged": metric_core_unchanged,
        "metric_core_files": metric_core,
        "tolerance_contract_unchanged": tolerance_contract_unchanged,
        "wrapper_changed_after_reference": True,
        "wrapper_change_scope": (
            "Select the frozen 20-paper subset, keep the remaining 13 rows "
            "as reserve, and downgrade claims to exploratory descriptive "
            "reporting. The primary value-matching and selective-readiness "
            "metric core was not changed."
        ),
        "selection_after_first_10_diagnostic": True,
        "confirmatory_superiority_claim_allowed": False,
        "reference_quality_warnings": progress.get("warnings", []),
        "status": (
            "valid_exploratory_post_checkpoint_refreeze"
            if valid
            else "invalid_reference_subset_refreeze"
        ),
        "claim_boundary": (
            "This audit does not recreate a pre-annotation confirmatory "
            "freeze. It verifies that the original metric core remained "
            "unchanged while the post-checkpoint 20-paper subset and its "
            "exploratory claim boundary were made explicit."
        ),
    }
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if valid else 2


if __name__ == "__main__":
    raise SystemExit(main())
