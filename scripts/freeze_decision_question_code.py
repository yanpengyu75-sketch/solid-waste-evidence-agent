from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_question_construction_v1.json"
FILES = (
    "src/solid_waste_lci_agent/decision_question_packet.py",
    "scripts/build_decision_question_packet_batch.py",
    "configs/decision_question_construction_v1.json",
)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    queue = ROOT / config["source_queue"]
    packet_root = ROOT / config["packet_root"]
    batch_audit = ROOT / config["batch_audit"]
    outputs_absent = not packet_root.exists() and not batch_audit.exists()
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    report = {
        "audit_id": "decision_question_code_freeze_v1",
        "generated_at": config["designed_at"],
        "freeze_commit": commit,
        "source_queue_sha256": _sha(queue),
        "files": [
            {"path": path, "sha256": _sha(ROOT / path)}
            for path in FILES
        ],
        "outputs_absent_before_first_call": outputs_absent,
        "used_for_tuning": False,
        "freeze_valid": outputs_absent,
    }
    output = ROOT / config["code_freeze_audit"]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
