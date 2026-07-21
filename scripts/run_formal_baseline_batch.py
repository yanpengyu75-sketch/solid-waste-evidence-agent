from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.formal_baselines import (
    run_direct_llm_baseline,
    run_keyword_rule_baseline,
)
from solid_waste_lci_agent.ingest import ingest_document
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evidence_readiness_formal_baselines_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, payload: Any) -> None:
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    input_freeze = _json(ROOT / config["agent_input_freeze_audit"])
    if _sha(manifest_path) != input_freeze[
        "agent_input_manifest_sha256"
    ]:
        raise RuntimeError("formal input manifest hash mismatch")
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    output_root = ROOT / config["baseline_output_root"]

    def run_one(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
        paper_id = row["paper_id"]
        source = ROOT / row["source_path"]
        if _sha(source) != row["source_sha256"]:
            return paper_id, {
                "status": "failed",
                "source_hash_match": False,
                "errors": ["source_hash_mismatch"],
            }
        output = output_root / paper_id
        result_path = output / "baseline_run_result.json"
        if result_path.exists():
            result = _json(result_path)
            method_outputs_complete = all(
                (output / f"{method}.json").exists()
                for method in config["methods"]
            )
            if (
                result.get("status") == "completed"
                and method_outputs_complete
            ):
                result["resumed_existing_result"] = True
                return paper_id, result
        document = ingest_document(source)
        rule = run_keyword_rule_baseline(
            document,
            row["scientific_question"],
        )
        direct = run_direct_llm_baseline(
            document,
            row["scientific_question"],
            client=LLMClient(
                model=config["model"],
                reasoning_effort=config["reasoning_effort"],
                timeout=int(config["model_timeout_seconds"]),
            ),
            max_source_chars=int(config["max_source_chars"]),
        )
        _write(output / "keyword_rule.json", rule)
        _write(output / "direct_llm.json", direct)
        result = {
            "paper_id": paper_id,
            "status": "completed",
            "source_hash_match": True,
            "scientific_question": row["scientific_question"],
            "model_id": config["model"],
            "methods": {
                "direct_llm": {
                    "answer_status": direct.answer_status,
                    "quote_verified": direct.quote_verified,
                    "confidence": direct.self_reported_confidence,
                },
                "keyword_rule": {
                    "answer_status": rule.answer_status,
                    "quote_verified": rule.quote_verified,
                    "confidence": rule.self_reported_confidence,
                },
            },
            "errors": [],
            "resumed_existing_result": False,
        }
        _write(result_path, result)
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
                    "paper_id": paper_id,
                    "status": "failed",
                    "source_hash_match": False,
                    "errors": [f"{type(exc).__name__}: {exc}"],
                    "resumed_existing_result": False,
                }
                errors.append(
                    f"{paper_id}:{type(exc).__name__}:{exc}"
                )
                _write(
                    output_root / paper_id / "baseline_run_result.json",
                    result,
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
    method_counts: dict[str, Counter[str]] = {
        method: Counter() for method in config["methods"]
    }
    quote_verified_counts = Counter()
    for row in ordered:
        for method, payload in row.get("methods", {}).items():
            method_counts[method][payload["answer_status"]] += 1
            quote_verified_counts[method] += int(
                payload["quote_verified"]
            )
    audit = {
        "audit_id": "formal_baseline_batch_run_v1",
        "generated_at": "2026-07-16",
        "agent_input_manifest_sha256": _sha(manifest_path),
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "methods": config["methods"],
        "model": config["model"],
        "status_counts_by_method": {
            method: dict(sorted(counts.items()))
            for method, counts in method_counts.items()
        },
        "quote_verified_count_by_method": dict(
            sorted(quote_verified_counts.items())
        ),
        "all_source_hashes_match": all(
            row.get("source_hash_match") is True for row in ordered
        ),
        "technical_exception_count": len(errors),
        "technical_exceptions": errors,
        "used_for_tuning": False,
        "formal_accuracy_claim_allowed": False,
        "human_reference_pending": True,
        "papers": ordered,
    }
    _write(ROOT / config["baseline_batch_audit"], audit)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
