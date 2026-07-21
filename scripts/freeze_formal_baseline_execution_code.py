from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evidence_readiness_formal_baselines_v1.json"
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_baseline_execution_code_freeze_audit.json"
)
EVALUATION_FILES = (
    "src/solid_waste_lci_agent/formal_baselines.py",
    "scripts/run_formal_baseline_batch.py",
    "scripts/audit_formal_baseline_execution.py",
)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    output_root = ROOT / config["baseline_output_root"]
    execution_audit = ROOT / config["baseline_execution_audit"]
    batch_audit = ROOT / config["baseline_batch_audit"]
    outputs_absent = (
        not output_root.exists()
        and not execution_audit.exists()
        and not batch_audit.exists()
    )
    report = {
        "audit_id": "formal_baseline_execution_code_freeze_v1",
        "generated_at": "2026-07-16",
        "evaluation_code_commit": commit,
        "evaluation_files": [
            {
                "path": path,
                "sha256": _sha(ROOT / path),
            }
            for path in EVALUATION_FILES
        ],
        "agent_input_manifest_sha256": _sha(
            ROOT / config["agent_input_manifest"]
        ),
        "formal_baseline_outputs_absent_before_run": outputs_absent,
        "used_for_tuning": False,
        "freeze_valid": outputs_absent,
    }
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
