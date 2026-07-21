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
CONFIG = ROOT / "configs/decision_question_supplement_recovery_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    batch = _json(ROOT / config["original_batch_audit"])
    original = next(
        row
        for row in batch["papers"]
        if row["paper_id"] == config["paper_id"]
    )
    if original["status"] != config["original_status_required"]:
        raise RuntimeError("recovery paper does not have required status")
    if not any(
        config["original_issue_required"] in issue
        for issue in original["review_items"]
    ):
        raise RuntimeError("recovery paper lacks required technical issue")
    with (ROOT / config["source_queue"]).open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        row = next(
            item
            for item in csv.DictReader(stream)
            if item["paper_id"] == config["paper_id"]
        )
    source = ROOT / row["source_path"]
    if _sha(source) != row["source_sha256"]:
        raise RuntimeError("source hash mismatch")
    output = ROOT / config["output_root"] / row["paper_id"]
    if output.exists():
        raise RuntimeError("technical recovery output already exists")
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
    report = {
        "audit_id": "decision_question_supplement_recovery_v1",
        "generated_at": config["designed_at"],
        "freeze_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "paper_id": row["paper_id"],
        "original_status": original["status"],
        "original_review_items": original["review_items"],
        "recovery_status": result["status"],
        "recovery_review_items": result["review_items"],
        "source_sha256": row["source_sha256"],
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
    audit_path = ROOT / config["recovery_audit"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
