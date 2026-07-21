from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.claim_agent import (
    run_claim_readiness_agent,
)
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evidence_readiness_formal_agent_run_v1.json"
BATCH_AUDIT = (
    ROOT
    / "results/evidence_readiness_v3/formal_agent_batch_run_audit.json"
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normalise_result_paths(result: dict[str, Any]) -> dict[str, Any]:
    for field in ("claims_path", "readiness_path"):
        value = result.get(field)
        if not value:
            continue
        path = Path(value)
        if path.is_absolute():
            try:
                result[field] = str(path.relative_to(ROOT))
            except ValueError:
                pass
    return result


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    freeze_path = ROOT / config["agent_input_freeze_audit"]
    freeze = _json(freeze_path)
    if _sha(manifest_path) != freeze["agent_input_manifest_sha256"]:
        raise RuntimeError("frozen Agent input manifest hash mismatch")
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    output_root = ROOT / config["agent_output_root"]

    def run_one(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
        paper_id = row["paper_id"]
        source = ROOT / row["source_path"]
        output = output_root / paper_id
        result_path = output / "claim_run_result.json"
        if _sha(source) != row["source_sha256"]:
            return paper_id, {
                "status": "failed",
                "source_hash_match": False,
                "review_items": ["source_hash_mismatch"],
            }
        if result_path.exists():
            result = _normalise_result_paths(_json(result_path))
            result_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            result["resumed_existing_result"] = True
            result["source_hash_match"] = True
            return paper_id, result
        result = _normalise_result_paths(
            run_claim_readiness_agent(
                source,
                output,
                client=LLMClient(
                    model=config["model"],
                    reasoning_effort=config["reasoning_effort"],
                    timeout=int(config["model_timeout_seconds"]),
                ),
                max_retries=int(config["max_retries"]),
                max_source_chars=int(config["max_source_chars"]),
                scientific_question=row["scientific_question"],
                max_claims=int(row["max_claims"]),
            ).model_dump(mode="json")
        )
        result_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        result["resumed_existing_result"] = False
        result["source_hash_match"] = True
        return paper_id, result

    completed: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(
        max_workers=max(1, int(config["parallel_workers"]))
    ) as pool:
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
        "audit_id": "formal_claim_agent_batch_run_v1",
        "generated_at": "2026-07-16",
        "agent_input_manifest_sha256": _sha(manifest_path),
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "model": config["model"],
        "reasoning_effort": config["reasoning_effort"],
        "workers": config["parallel_workers"],
        "status_counts": dict(sorted(status_counts.items())),
        "all_source_hashes_match": all(
            row.get("source_hash_match") is True for row in ordered
        ),
        "technical_exception_count": len(errors),
        "technical_exceptions": errors,
        "used_for_tuning": False,
        "machine_provisional_reference_not_gold": True,
        "papers": ordered,
    }
    BATCH_AUDIT.parent.mkdir(parents=True, exist_ok=True)
    BATCH_AUDIT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
