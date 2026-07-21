from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_question_packet import (
    run_decision_question_packet_builder,
)
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT
    / "configs/decision_question_initial_needs_review_recovery_v1.json"
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    batch = _json(ROOT / config["original_batch_audit"])
    needs_review = {
        row["paper_id"]: row
        for row in batch["papers"]
        if row["status"] == "needs_review"
    }
    if len(needs_review) != int(config["expected_needs_review_count"]):
        raise RuntimeError("initial needs_review count changed")
    with (ROOT / config["source_queue"]).open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = [
            row
            for row in csv.DictReader(stream)
            if row["paper_id"] in needs_review
        ]
    rows.sort(key=lambda row: int(row["queue_rank"]))
    output_root = ROOT / config["output_root"]
    if output_root.exists():
        raise RuntimeError("initial recovery output already exists")

    def run_one(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
        source = ROOT / row["source_path"]
        if _sha(source) != row["source_sha256"]:
            raise RuntimeError(f"source hash mismatch:{row['paper_id']}")
        result = run_decision_question_packet_builder(
            source,
            output_root / row["paper_id"],
            provisional_decision_type=row[
                "provisional_decision_type"
            ],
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
        return row["paper_id"], result

    results: dict[str, dict[str, Any]] = {}
    errors = []
    with ThreadPoolExecutor(
        max_workers=int(config["parallel_workers"])
    ) as pool:
        futures = {pool.submit(run_one, row): row for row in rows}
        for index, future in enumerate(as_completed(futures), start=1):
            row = futures[future]
            try:
                paper_id, result = future.result()
            except Exception as exc:
                paper_id = row["paper_id"]
                result = {
                    "status": "failed",
                    "review_items": [
                        f"{type(exc).__name__}: {exc}"
                    ],
                }
                errors.append(
                    f"{paper_id}:{type(exc).__name__}:{exc}"
                )
            results[paper_id] = result
            print(
                f"[{index}/{len(rows)}] {paper_id}: "
                f"{result.get('status')}",
                flush=True,
            )

    ordered = [
        {
            "queue_rank": int(row["queue_rank"]),
            "paper_id": row["paper_id"],
            "doi": row["doi"],
            "original_review_items": needs_review[
                row["paper_id"]
            ]["review_items"],
            **results[row["paper_id"]],
        }
        for row in rows
    ]
    completed = [
        row["paper_id"]
        for row in ordered
        if row["status"] == "completed"
    ]
    report = {
        "audit_id": "decision_question_initial_needs_review_recovery_v1",
        "generated_at": config["designed_at"],
        "freeze_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "paper_count": len(rows),
        "completed_count": len(completed),
        "selected_twentieth_paper_id": (
            completed[0] if completed else None
        ),
        "selection_rule": config["selection_rule"],
        "prompt_changed": False,
        "schema_changed": False,
        "validator_changed": False,
        "reference_answer_inspected": False,
        "used_for_tuning": False,
        "machine_provisional_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "technical_exception_count": len(errors),
        "technical_exceptions": errors,
        "papers": ordered,
        "claim_boundary": config["claim_boundary"],
    }
    audit_path = ROOT / config["recovery_audit"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if completed and not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
