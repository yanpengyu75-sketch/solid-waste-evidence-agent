from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.formal_baselines import BaselineAnswer


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evidence_readiness_formal_baselines_v1.json"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_blob(commit: str, path: str) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", f"{commit}:{path}"],
        cwd=ROOT,
        text=True,
    ).strip()


def _current_blob(path: str) -> str:
    return subprocess.check_output(
        ["git", "hash-object", path],
        cwd=ROOT,
        text=True,
    ).strip()


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    freeze_path = (
        ROOT
        / "results/evidence_readiness_v3"
        / "formal_baseline_execution_code_freeze_audit.json"
    )
    freeze = _json(freeze_path)
    output_root = ROOT / config["baseline_output_root"]
    code_rows = []
    for item in freeze["evaluation_files"]:
        path = item["path"]
        code_rows.append(
            {
                "path": path,
                "frozen_blob": _git_blob(
                    freeze["evaluation_code_commit"],
                    path,
                ),
                "current_blob": _current_blob(path),
                "matches_frozen_commit": (
                    _git_blob(
                        freeze["evaluation_code_commit"],
                        path,
                    )
                    == _current_blob(path)
                ),
            }
        )

    errors: list[str] = []
    status_counts: dict[str, Counter[str]] = {
        method: Counter() for method in config["methods"]
    }
    quote_counts = Counter()
    paper_rows = []
    for row in rows:
        paper_id = row["paper_id"]
        source = ROOT / row["source_path"]
        run_dir = output_root / paper_id
        result_path = run_dir / "baseline_run_result.json"
        method_payloads: dict[str, Any] = {}
        if not result_path.exists():
            errors.append(f"run_missing:{paper_id}")
        for method in config["methods"]:
            path = run_dir / f"{method}.json"
            if not path.exists():
                errors.append(f"method_output_missing:{paper_id}:{method}")
                continue
            answer = BaselineAnswer.model_validate(_json(path))
            method_payloads[method] = answer
            status_counts[method][answer.answer_status] += 1
            quote_counts[method] += int(answer.quote_verified)
            if answer.scientific_question != row["scientific_question"]:
                errors.append(f"question_mismatch:{paper_id}:{method}")
        paper_rows.append(
            {
                "paper_id": paper_id,
                "source_hash_match": (
                    source.exists()
                    and _sha(source) == row["source_sha256"]
                ),
                "method_count": len(method_payloads),
                "direct_llm_answer_status": (
                    method_payloads["direct_llm"].answer_status
                    if "direct_llm" in method_payloads
                    else None
                ),
                "keyword_rule_answer_status": (
                    method_payloads["keyword_rule"].answer_status
                    if "keyword_rule" in method_payloads
                    else None
                ),
            }
        )
    execution_valid = bool(
        freeze["freeze_valid"]
        and all(item["matches_frozen_commit"] for item in code_rows)
        and len(paper_rows) == len(rows)
        and all(
            item["source_hash_match"]
            and item["method_count"] == len(config["methods"])
            for item in paper_rows
        )
        and not errors
    )
    audit = {
        "evaluation_id": config["evaluation_id"],
        "generated_at": "2026-07-16",
        "frozen_baseline_execution_valid": execution_valid,
        "expected_paper_count": len(rows),
        "present_paper_count": sum(
            item["method_count"] == len(config["methods"])
            for item in paper_rows
        ),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "methods": config["methods"],
        "status_counts_by_method": {
            method: dict(sorted(counts.items()))
            for method, counts in status_counts.items()
        },
        "quote_verified_count_by_method": dict(sorted(quote_counts.items())),
        "baseline_code_files": code_rows,
        "paper_rows": paper_rows,
        "error_count": len(errors),
        "errors": errors,
        "used_for_tuning": False,
        "formal_accuracy_claim_allowed": False,
        "human_reference_pending": True,
        "claim_boundary": (
            "This audit establishes paired frozen baseline execution only. "
            "It does not establish answer accuracy before the blinded expert "
            "reference is completed."
        ),
    }
    output = ROOT / config["baseline_execution_audit"]
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if execution_valid else 2


if __name__ == "__main__":
    raise SystemExit(main())
