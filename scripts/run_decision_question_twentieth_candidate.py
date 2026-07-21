from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_question_packet import (
    run_decision_question_packet_builder,
)
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_question_twentieth_candidate_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    queue_path = ROOT / config["source_queue"]
    with queue_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 1:
        raise RuntimeError("twentieth candidate queue must contain exactly one row")
    row = rows[0]
    source = ROOT / row["source_path"]
    if _sha(source) != row["source_sha256"]:
        raise RuntimeError("twentieth candidate source hash mismatch")

    inherited_audit = _json(ROOT / config["inherited_code_freeze_audit"])
    if not inherited_audit.get("freeze_valid"):
        raise RuntimeError("inherited decision-question code freeze is invalid")
    inherited_config = ROOT / config["inherited_constructor_config"]
    recorded_config = next(
        (
            item["sha256"]
            for item in inherited_audit.get("files", [])
            if item.get("path") == config["inherited_constructor_config"]
        ),
        None,
    )
    if recorded_config is None or _sha(inherited_config) != recorded_config:
        raise RuntimeError("inherited constructor config hash mismatch")

    output = ROOT / config["packet_root"] / row["paper_id"]
    if output.exists():
        raise RuntimeError("twentieth candidate output already exists")

    result = run_decision_question_packet_builder(
        source,
        output,
        provisional_decision_type=row["provisional_decision_type"],
        provisional_page=int(row["provisional_page"]),
        provisional_quote=row["provisional_quote"],
        client=LLMClient(
            model=config["model"],
            reasoning_effort=config["reasoning_effort"],
            timeout=int(config["model_timeout_seconds"]),
        ),
        max_retries=int(config["max_retries"]),
        max_source_chars=int(config["max_source_chars"]),
    ).model_dump(mode="json")

    audit = {
        "audit_id": "decision_question_twentieth_candidate_v1",
        "generated_at": config["designed_at"],
        "freeze_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "candidate_count": len(rows),
        "paper_id": row["paper_id"],
        "doi": row["doi"],
        "source_sha256": row["source_sha256"],
        "source_pdf_verified_before_call": True,
        "inherited_constructor_config": config["inherited_constructor_config"],
        "inherited_code_freeze_audit": config["inherited_code_freeze_audit"],
        "prompt_changed": False,
        "schema_changed": False,
        "validator_changed": False,
        "reference_answer_inspected": False,
        "used_for_tuning": False,
        "machine_provisional_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "result": result,
        "claim_boundary": config["claim_boundary"],
    }
    audit_path = ROOT / config["audit_path"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
