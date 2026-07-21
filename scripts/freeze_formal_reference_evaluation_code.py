from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/evidence_readiness_single_expert_reference_v1.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_evaluation_code_freeze_audit.json"
)
EVALUATION_FILES = (
    "configs/evidence_readiness_single_expert_reference_v1.json",
    "src/solid_waste_lci_agent/formal_reference_evaluation.py",
    "src/solid_waste_lci_agent/selective_validation.py",
    "scripts/evaluate_completed_formal_reference.py",
    "scripts/audit_formal_single_expert_reference_packet.py",
)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    packet_audit = _json(ROOT / config["packet_audit"])
    agent_audit = _json(
        ROOT / "results/evidence_readiness_v3/formal_execution_audit.json"
    )
    baseline_audit = _json(
        ROOT
        / "results/evidence_readiness_v3"
        / "formal_baseline_execution_audit.json"
    )
    working = ROOT / config["working_workbook"]
    final_reference = (
        ROOT
        / "results/evidence_readiness_v3"
        / "single_expert_reference_audit.json"
    )
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    working_matches_blank_packet = bool(
        working.exists()
        and _sha(working)
        == packet_audit.get("working_workbook_initial_sha256")
        and packet_audit.get("completed_reference_count") == 0
    )
    freeze_valid = bool(
        working_matches_blank_packet
        and packet_audit.get("error_count") == 0
        and agent_audit.get(
            "frozen_query_conditioned_execution_valid"
        )
        is True
        and baseline_audit.get("frozen_baseline_execution_valid")
        is True
        and not final_reference.exists()
    )
    report = {
        "audit_id": "formal_reference_evaluation_code_freeze_v1",
        "generated_at": "2026-07-16",
        "supersedes_evaluation_freeze_commit": (
            "64ca49ee0647f15255ed3f252ebe40424a09e156"
        ),
        "supersession_reason": (
            "Chinese UI/input localization before any reference annotation"
        ),
        "metric_logic_changed": False,
        "completed_reference_count_at_refreeze": (
            packet_audit.get("completed_reference_count")
        ),
        "evaluation_code_commit": commit,
        "evaluation_files": [
            {
                "path": path,
                "sha256": _sha(ROOT / path),
            }
            for path in EVALUATION_FILES
        ],
        "blank_reference_workbook_sha256": (
            _sha(working) if working.exists() else None
        ),
        "working_matches_blank_packet": working_matches_blank_packet,
        "formal_agent_execution_valid": agent_audit.get(
            "frozen_query_conditioned_execution_valid", False
        ),
        "formal_baseline_execution_valid": baseline_audit.get(
            "frozen_baseline_execution_valid", False
        ),
        "completed_reference_absent_before_annotation": (
            not final_reference.exists()
        ),
        "used_for_tuning": False,
        "freeze_valid": freeze_valid,
        "claim_boundary": (
            "The answer-matching tolerances, baseline acceptance mapping, "
            "Agent claim selector and selective-risk calculations are frozen "
            "before any expert reference answer is entered."
        ),
    }
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if freeze_valid else 2


if __name__ == "__main__":
    raise SystemExit(main())
