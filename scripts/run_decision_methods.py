from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.claim_agent import (
    ClaimAgentRunResult,
    run_claim_readiness_agent,
)
from solid_waste_lci_agent.decision_answer import (
    DecisionMethodAnswer,
    adapt_agent_decision_answer,
    adapt_baseline_decision_answer,
)
from solid_waste_lci_agent.formal_baselines import (
    run_direct_llm_baseline,
    run_keyword_rule_baseline,
)
from solid_waste_lci_agent.ingest import ingest_document
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v1.json"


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


def _load_rows(
    manifest_path: Path,
    *,
    allowed: list[str],
    forbidden: set[str],
) -> list[dict[str, str]]:
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != allowed:
            raise RuntimeError("Agent input manifest columns changed")
        if forbidden & set(reader.fieldnames):
            raise RuntimeError("Reference field exposed to method runner")
        return list(reader)


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    input_freeze = _json(ROOT / config["agent_input_freeze_audit"])
    code_freeze = _json(ROOT / config["method_code_freeze_audit"])
    if not input_freeze.get("freeze_valid"):
        raise RuntimeError("Agent input freeze is invalid")
    if not code_freeze.get("freeze_valid"):
        raise RuntimeError("method code freeze is invalid")
    if _sha(manifest_path) != input_freeze[
        "agent_input_manifest_sha256"
    ]:
        raise RuntimeError("Agent input manifest hash mismatch")
    rows = _load_rows(
        manifest_path,
        allowed=list(config["input_manifest_allowed_fields"]),
        forbidden=set(config["input_manifest_forbidden_fields"]),
    )
    output_root = ROOT / config["method_output_root"]

    def run_one(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
        paper_id = row["paper_id"]
        source = ROOT / row["source_path"]
        output = output_root / paper_id
        aggregate_path = output / "method_run_result.json"
        answer_paths = {
            method: output / f"{method}_decision_answer.json"
            for method in config["methods"]
        }
        if _sha(source) != row["source_sha256"]:
            return paper_id, {
                "paper_id": paper_id,
                "status": "failed",
                "source_hash_match": False,
                "errors": ["source_hash_mismatch"],
            }
        if aggregate_path.exists() and all(
            path.exists() for path in answer_paths.values()
        ):
            result = _json(aggregate_path)
            if result.get("status") in {
                "completed",
                "completed_with_method_failure",
            }:
                result["resumed_existing_result"] = True
                return paper_id, result

        output.mkdir(parents=True, exist_ok=True)
        document = ingest_document(source)
        question = row["scientific_question"]
        decision_type = row["decision_type"]
        model_client = LLMClient(
            model=config["model"],
            reasoning_effort=config["reasoning_effort"],
            timeout=int(config["model_timeout_seconds"]),
        )

        method_errors: list[str] = []
        agent_output = output / "agent_raw"
        existing_agent_run = agent_output / "claim_run_result.json"
        if existing_agent_run.exists():
            agent_run = ClaimAgentRunResult.model_validate(
                _json(existing_agent_run)
            )
        else:
            agent_run = run_claim_readiness_agent(
                source,
                agent_output,
                client=model_client,
                max_retries=int(config["max_retries"]),
                max_source_chars=int(config["max_source_chars"]),
                scientific_question=question,
                max_claims=int(row["max_claims"]),
            )
        claim_path = agent_output / "claim_extraction.json"
        claim_batch = _json(claim_path) if claim_path.exists() else None
        agent_answer = adapt_agent_decision_answer(
            paper_id=paper_id,
            scientific_question=question,
            decision_type=decision_type,
            run_result=agent_run.model_dump(mode="json"),
            claim_batch=claim_batch,
        )

        keyword_raw = run_keyword_rule_baseline(document, question)
        keyword_answer = adapt_baseline_decision_answer(
            paper_id=paper_id,
            decision_type=decision_type,
            baseline=keyword_raw,
        )
        direct_raw_path = output / "direct_llm_raw.json"
        direct_raw = None
        direct_errors = []
        if direct_raw_path.exists():
            try:
                direct_answer = adapt_baseline_decision_answer(
                    paper_id=paper_id,
                    decision_type=decision_type,
                    baseline=_json(direct_raw_path),
                )
            except Exception as exc:
                direct_errors.append(
                    f"stored_direct_output:{type(exc).__name__}:{exc}"
                )
        else:
            direct_answer = None
        for attempt in range(
            1,
            int(config["max_retries"]) + 2,
        ):
            if direct_answer is not None:
                break
            try:
                direct_raw = run_direct_llm_baseline(
                    document,
                    question,
                    client=LLMClient(
                        model=config["model"],
                        reasoning_effort=config["reasoning_effort"],
                        timeout=int(config["model_timeout_seconds"]),
                    ),
                    max_source_chars=int(config["max_source_chars"]),
                )
                direct_answer = adapt_baseline_decision_answer(
                    paper_id=paper_id,
                    decision_type=decision_type,
                    baseline=direct_raw,
                )
            except Exception as exc:
                direct_errors.append(
                    f"attempt_{attempt}:{type(exc).__name__}:{exc}"
                )
        if direct_answer is None:
            method_errors.extend(
                f"direct_llm:{item}" for item in direct_errors
            )
            direct_answer = DecisionMethodAnswer(
                paper_id=paper_id,
                method="direct_llm",
                scientific_question=question,
                decision_type=decision_type,
                answer_status="failed",
                predicted_choice=None,
                ranking_items=[],
                optimum_parameters=[],
                outcome_values=[],
                outcome_unit_or_type=None,
                selected_claim_id=None,
                locator="",
                quote="",
                source_quote_verified=False,
                self_reported_or_deterministic_confidence=0.0,
                selection_notes=direct_errors,
            )

        if direct_raw is not None:
            _write(direct_raw_path, direct_raw)
        _write(output / "keyword_rule_raw.json", keyword_raw)
        answers = {
            "agent": agent_answer,
            "direct_llm": direct_answer,
            "keyword_rule": keyword_answer,
        }
        for method, answer in answers.items():
            _write(answer_paths[method], answer)
        result = {
            "paper_id": paper_id,
            "doi": row["doi"],
            "process_family": row["process_family"],
            "decision_type": decision_type,
            "status": (
                "completed_with_method_failure"
                if method_errors
                else "completed"
            ),
            "source_hash_match": True,
            "source_sha256": row["source_sha256"],
            "scientific_question": question,
            "methods": {
                method: {
                    "answer_status": answer.answer_status,
                    "source_quote_verified": (
                        answer.source_quote_verified
                    ),
                    "confidence": (
                        answer
                        .self_reported_or_deterministic_confidence
                    ),
                }
                for method, answer in answers.items()
            },
            "machine_provisional_reference_not_gold": True,
            "used_for_tuning": False,
            "formal_accuracy_claim_allowed": False,
            "errors": method_errors,
            "resumed_existing_result": False,
        }
        _write(aggregate_path, result)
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
                    output_root / paper_id / "method_run_result.json",
                    result,
                )
            completed[paper_id] = result
            print(
                f"[{index}/{len(rows)}] {paper_id}: "
                f"{result.get('status')}",
                flush=True,
            )

    ordered = [completed[row["paper_id"]] for row in rows]
    method_failures = [
        f"{row['paper_id']}:{error}"
        for row in ordered
        for error in row.get("errors", [])
    ]
    method_status = {
        method: Counter(
            row.get("methods", {})
            .get(method, {})
            .get("answer_status", "failed")
            for row in ordered
        )
        for method in config["methods"]
    }
    quote_verified = {
        method: sum(
            bool(
                row.get("methods", {})
                .get(method, {})
                .get("source_quote_verified")
            )
            for row in ordered
        )
        for method in config["methods"]
    }
    audit = {
        "audit_id": "decision_method_batch_run_v1",
        "generated_at": config["designed_at"],
        "agent_input_manifest_sha256": _sha(manifest_path),
        "method_code_freeze_commit": code_freeze["freeze_commit"],
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "methods": config["methods"],
        "model": config["model"],
        "reasoning_effort": config["reasoning_effort"],
        "method_answer_status_counts": {
            method: dict(sorted(counts.items()))
            for method, counts in method_status.items()
        },
        "source_quote_verified_counts": quote_verified,
        "all_source_hashes_match": all(
            row.get("source_hash_match") is True for row in ordered
        ),
        "technical_exception_count": len(errors) + len(method_failures),
        "technical_exceptions": [*errors, *method_failures],
        "machine_provisional_reference_not_gold": True,
        "used_for_tuning": False,
        "formal_accuracy_claim_allowed": False,
        "papers": ordered,
        "claim_boundary": config["claim_boundary"],
    }
    _write(ROOT / config["method_batch_audit"], audit)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
