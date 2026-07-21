from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.question_packet import (
    run_question_packet_builder,
)


ROOT = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalise_result_path(result: dict[str, Any]) -> dict[str, Any]:
    value = result.get("question_packet_path")
    if value:
        path = Path(value)
        if path.is_absolute():
            try:
                result["question_packet_path"] = str(
                    path.relative_to(ROOT)
                )
            except ValueError:
                pass
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build machine-provisional question packets for a frozen or "
            "development manifest with resumable parallel model calls."
        )
    )
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--model", default="gpt-5.6-terra")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--max-retries", type=int, default=1)
    parser.add_argument("--max-source-chars", type=int, default=60_000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    manifest_path = ROOT / args.manifest
    output_root = ROOT / args.output_root
    audit_path = ROOT / args.audit
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    if args.limit > 0:
        rows = rows[: args.limit]
    errors: list[str] = []

    def run_one(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
        paper_id = row["paper_id"]
        source = ROOT / row["local_path"]
        output = output_root / paper_id
        result_path = output / "question_packet_run_result.json"
        if _sha(source) != row["sha256"]:
            return paper_id, {
                "status": "failed",
                "source_hash_match": False,
                "review_items": ["source_hash_mismatch"],
            }
        if result_path.exists():
            result = _normalise_result_path(_read_json(result_path))
            result_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            result["resumed_existing_result"] = True
            result["source_hash_match"] = True
            return paper_id, result
        result = _normalise_result_path(
            run_question_packet_builder(
                source,
                output,
                client=LLMClient(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout=args.timeout,
                ),
                max_retries=args.max_retries,
                max_source_chars=args.max_source_chars,
            ).model_dump(mode="json")
        )
        result["resumed_existing_result"] = False
        result["source_hash_match"] = True
        return paper_id, result

    completed: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(run_one, row): row for row in rows}
        for index, future in enumerate(
            as_completed(futures),
            start=1,
        ):
            row = futures[future]
            try:
                paper_id, result = future.result()
            except Exception as exc:
                paper_id = row["paper_id"]
                result = {
                    "status": "failed",
                    "source_hash_match": False,
                    "review_items": [
                        f"{type(exc).__name__}: {exc}"
                    ],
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
        "audit_id": "question_packet_batch_v1",
        "manifest": args.manifest,
        "manifest_sha256": _sha(manifest_path),
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "workers": max(1, args.workers),
        "status_counts": dict(sorted(status_counts.items())),
        "completed_packet_count": status_counts.get("completed", 0),
        "all_source_hashes_match": all(
            row.get("source_hash_match") is True for row in ordered
        ),
        "machine_provisional_not_gold": True,
        "used_for_tuning_values": sorted(
            {
                row.get("used_for_tuning", "")
                for row in rows
            }
        ),
        "error_count": len(errors),
        "errors": errors,
        "papers": ordered,
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
