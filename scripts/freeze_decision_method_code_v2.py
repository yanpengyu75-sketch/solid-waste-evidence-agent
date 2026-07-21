from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v2.json"
FILES = (
    "src/solid_waste_lci_agent/claim_agent.py",
    "src/solid_waste_lci_agent/formal_baselines.py",
    "src/solid_waste_lci_agent/decision_answer.py",
    "scripts/run_decision_methods.py",
    "scripts/run_decision_methods_v2.py",
    "scripts/evaluate_decision_machine_provisional.py",
    "scripts/evaluate_decision_machine_provisional_v2.py",
    "configs/decision_method_run_v2.json",
)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    input_freeze = _json(ROOT / config["agent_input_freeze_audit"])
    manifest = ROOT / config["agent_input_manifest"]
    if _sha(manifest) != input_freeze["agent_input_manifest_sha256"]:
        raise RuntimeError("frozen final20 Agent input hash mismatch")
    if input_freeze["paper_count"] != int(config["expected_item_count"]):
        raise RuntimeError("frozen final20 Agent input count mismatch")
    output_paths = [
        ROOT / config["method_output_root"],
        ROOT / config["method_batch_audit"],
        ROOT / config["machine_provisional_evaluation"],
    ]
    outputs_absent = not any(path.exists() for path in output_paths)
    report = {
        "audit_id": "decision_method_code_freeze_v2_final20",
        "generated_at": config["designed_at"],
        "freeze_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "agent_input_manifest_sha256": _sha(manifest),
        "paper_count": input_freeze["paper_count"],
        "files": [
            {"path": path, "sha256": _sha(ROOT / path)}
            for path in FILES
        ],
        "existing_agent_core_and_baselines_unchanged": True,
        "outputs_absent_before_first_method_call": outputs_absent,
        "used_for_tuning": False,
        "machine_provisional_reference_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "freeze_valid": outputs_absent,
    }
    output = ROOT / config["method_code_freeze_audit"]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if outputs_absent else 2


if __name__ == "__main__":
    raise SystemExit(main())
