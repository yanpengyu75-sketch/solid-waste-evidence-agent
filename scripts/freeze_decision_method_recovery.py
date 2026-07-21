from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v1.json"
RECOVERY = (
    ROOT
    / "results/decision_preservation_v1/"
    "decision_method_technical_recovery_audit_v1.json"
)
INITIAL = (
    ROOT
    / "results/decision_preservation_v1/"
    "decision_method_batch_run_audit_initial_v1.json"
)
RECOVERY_FILES = (
    "scripts/run_decision_methods.py",
    "scripts/evaluate_decision_machine_provisional.py",
    "scripts/freeze_decision_method_recovery.py",
)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    current_batch = ROOT / config["method_batch_audit"]
    if not current_batch.exists():
        raise RuntimeError("initial method batch audit is missing")
    if not INITIAL.exists():
        shutil.copy2(current_batch, INITIAL)
    initial = _json(INITIAL)
    exceptions = list(initial.get("technical_exceptions", []))
    eligible = bool(
        initial.get("technical_exception_count") == 1
        and len(exceptions) == 1
        and "scalar baseline answer requires one value" in exceptions[0]
    )
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    report = {
        "audit_id": "decision_method_technical_recovery_v1",
        "generated_at": config["designed_at"],
        "original_method_freeze_commit": _json(
            ROOT / config["method_code_freeze_audit"]
        )["freeze_commit"],
        "recovery_commit": commit,
        "initial_batch_audit": str(INITIAL.relative_to(ROOT)),
        "initial_batch_audit_sha256": _sha(INITIAL),
        "initial_successful_papers": sum(
            row.get("status") == "completed"
            for row in initial["papers"]
        ),
        "initial_failed_papers": [
            row["paper_id"]
            for row in initial["papers"]
            if row.get("status") == "failed"
        ],
        "trigger": exceptions,
        "recovery_scope": [
            "reuse existing successful method outputs without rerunning",
            "reuse the failed paper's existing Agent output",
            "retry the unchanged Direct LLM prompt after schema validation failure",
            "isolate any remaining Direct LLM failure at method level",
            "allow diagnostic evaluation to report rather than hide technical failures"
        ],
        "prompt_changed": False,
        "agent_core_changed": False,
        "baseline_core_changed": False,
        "reference_used_for_recovery": False,
        "used_for_tuning": False,
        "files": [
            {"path": path, "sha256": _sha(ROOT / path)}
            for path in RECOVERY_FILES
        ],
        "recovery_valid": eligible,
    }
    RECOVERY.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if eligible else 2


if __name__ == "__main__":
    raise SystemExit(main())
