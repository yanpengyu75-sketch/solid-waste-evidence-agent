from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_question_packet import (
    run_decision_question_packet_builder,
)
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_question_construction_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    queue_path = ROOT / config["source_queue"]
    with queue_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != int(config["source_queue_expected_rows"]):
        raise RuntimeError("decision construction queue size mismatch")
    output_root = ROOT / config["packet_root"]

    def run_one(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
        paper_id = row["paper_id"]
        source = ROOT / row["source_path"]
        if _sha(source) != row["source_sha256"]:
            return paper_id, {
                "status": "failed",
                "source_hash_match": False,
                "review_items": ["source_hash_mismatch"],
            }
        output = output_root / paper_id
        result_path = output / "decision_question_run_result.json"
        if result_path.exists():
            result = _json(result_path)
            packet_path = output / "decision_question_packet.json"
            if (
                result["status"] in {
                    "completed",
                    "needs_review",
                    "abstained",
                }
                and (
                    result["status"] == "abstained"
                    or packet_path.exists()
                )
            ):
                result["resumed_existing_result"] = True
                result["source_hash_match"] = True
                return paper_id, result
        result = run_decision_question_packet_builder(
            source,
            output,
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
        result["resumed_existing_result"] = False
        result["source_hash_match"] = True
        return paper_id, result

    completed: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(
        max_workers=max(1, int(config["parallel_workers"]))
    ) as pool:
        futures = {pool.submit(run_one, row): row for row in rows}
        for index, future in enumerate(as_completed(futures), start=1):
            row = futures[future]
            paper_id = row["paper_id"]
            try:
                paper_id, result = future.result()
            except Exception as exc:
                result = {
                    "status": "failed",
                    "source_hash_match": False,
                    "review_items": [
                        f"{type(exc).__name__}: {exc}"
                    ],
                    "resumed_existing_result": False,
                }
                errors.append(
                    f"{paper_id}:{type(exc).__name__}:{exc}"
                )
            completed[paper_id] = result
            print(
                f"[{index}/{len(rows)}] {paper_id}: "
                f"{result.get('status')}",
                flush=True,
            )

    ordered = [
        {
            "paper_id": row["paper_id"],
            "doi": row["doi"],
            "process_family": row["process_family"],
            **completed[row["paper_id"]],
        }
        for row in rows
    ]
    status_counts = Counter(row["status"] for row in ordered)
    audit = {
        "audit_id": "decision_question_packet_batch_v1",
        "generated_at": config["designed_at"],
        "source_queue": config["source_queue"],
        "source_queue_sha256": _sha(queue_path),
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "model": config["model"],
        "reasoning_effort": config["reasoning_effort"],
        "status_counts": dict(sorted(status_counts.items())),
        "completed_packet_count": status_counts.get("completed", 0),
        "needs_review_packet_count": status_counts.get(
            "needs_review",
            0,
        ),
        "abstained_count": status_counts.get("abstained", 0),
        "all_source_hashes_match": all(
            row.get("source_hash_match") is True for row in ordered
        ),
        "machine_provisional_not_gold": True,
        "used_for_tuning": False,
        "formal_accuracy_claim_allowed": False,
        "technical_exception_count": len(errors),
        "technical_exceptions": errors,
        "papers": ordered,
        "claim_boundary": config["claim_boundary"],
    }
    audit_path = ROOT / config["batch_audit"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
