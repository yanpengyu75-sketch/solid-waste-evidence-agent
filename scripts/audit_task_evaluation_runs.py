from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_paper_id(paper_id: str) -> str:
    return paper_id.replace("/", "_").replace(":", "_")


def classify_review_item(item: str) -> str:
    lowered = item.lower()
    if "unverified quote" in lowered:
        return "unverified_quote"
    if "model needs_review" in lowered:
        return "model_needs_review"
    if "missing or unsupported required fields" in lowered:
        return "missing_required_field"
    if "cannot convert" in lowered or "not numeric" in lowered:
        return "unit_or_numeric_error"
    return "other_review_item"


def read_import_hashes(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            row["paper_id"]: row["sha256"]
            for row in csv.DictReader(handle)
            if row["verification_status"] == "verified_pdf"
        }


def build_audit(
    evaluation_config_path: Path,
    compiled_task_path: Path,
    runs_root: Path,
    *,
    import_manifest_path: Path | None = None,
) -> dict[str, Any]:
    evaluation = read_json(evaluation_config_path)
    compiled = read_json(compiled_task_path)
    freeze_audit_path = (
        Path(evaluation["output_dir"]) / "freeze_audit.json"
    )
    freeze_audit = read_json(freeze_audit_path)
    import_hashes = read_import_hashes(import_manifest_path)

    status_counts: Counter[str] = Counter()
    failure_modes: Counter[str] = Counter()
    schema_hashes: set[str] = set()
    paper_rows: list[dict[str, Any]] = []

    for paper in evaluation["selected_papers"]:
        paper_id = paper.get("paper_id") or paper["doi"]
        run_dir = runs_root / safe_paper_id(paper_id)
        result_path = run_dir / "task_run_result.json"
        if not result_path.exists():
            paper_rows.append(
                {
                    "paper_id": paper_id,
                    "doi": paper["doi"],
                    "run_present": False,
                }
            )
            continue

        result = read_json(result_path)
        run_compiled = read_json(run_dir / "compiled_task.json")
        extraction = read_json(run_dir / "task_extraction.json")
        document = read_json(run_dir / "document.json")
        schema_hashes.add(run_compiled["schema_hash"])
        status_counts[result["status"]] += 1

        for item in result["review_items"]:
            failure_modes[classify_review_item(item)] += 1
        if result.get("abstention_reason"):
            failure_modes[
                f"abstention:{result['abstention_reason']}"
            ] += 1

        field_status_counts: Counter[str] = Counter()
        verified_reported = 0
        target_reported = 0
        target_verified = 0
        for record in extraction["records"]:
            for field in record["fields"]:
                field_status_counts[field["status"]] += 1
                if field["status"] == "reported":
                    is_verified = bool(field["evidence"]["verified"])
                    verified_reported += int(is_verified)
                    if field["name"] == "target_product_yield":
                        target_reported += 1
                        target_verified += int(is_verified)

        imported_hash = import_hashes.get(paper_id)
        paper_rows.append(
            {
                "paper_id": paper_id,
                "doi": paper["doi"],
                "run_present": True,
                "status": result["status"],
                "abstention_reason": result.get("abstention_reason"),
                "schema_hash": run_compiled["schema_hash"],
                "schema_matches_frozen": (
                    run_compiled["schema_hash"]
                    == compiled["schema_hash"]
                ),
                "document_sha256": document["sha256"],
                "document_matches_verified_import": (
                    imported_hash == document["sha256"]
                    if imported_hash is not None
                    else None
                ),
                "extracted_record_count": result[
                    "extracted_record_count"
                ],
                "model_ready_row_count": result[
                    "model_ready_row_count"
                ],
                "reported_field_count": field_status_counts["reported"],
                "verified_reported_field_count": verified_reported,
                "needs_review_field_count": field_status_counts[
                    "needs_review"
                ],
                "not_reported_field_count": field_status_counts[
                    "not_reported"
                ],
                "reported_target_count": target_reported,
                "verified_reported_target_count": target_verified,
                "review_item_count": len(result["review_items"]),
                "model_mode": result["model_mode"],
                "model_id": result["model_id"],
            }
        )

    expected = len(evaluation["selected_papers"])
    present = sum(bool(row["run_present"]) for row in paper_rows)
    extracted_records = sum(
        int(row.get("extracted_record_count", 0)) for row in paper_rows
    )
    model_ready_rows = sum(
        int(row.get("model_ready_row_count", 0)) for row in paper_rows
    )
    imported_hash_checks = [
        row["document_matches_verified_import"]
        for row in paper_rows
        if row.get("run_present")
        and row.get("document_matches_verified_import") is not None
    ]
    current_compiled_hash = sha256_file(compiled_task_path)

    return {
        "evaluation_id": evaluation["evaluation_id"],
        "task_id": compiled["task_id"],
        "role": evaluation["role"],
        "selection_stage": evaluation["selection_stage"],
        "used_for_tuning": evaluation["used_for_tuning"],
        "allows_core_changes_after_run": evaluation[
            "allows_core_changes_after_run"
        ],
        "allows_schema_changes_after_run": evaluation[
            "allows_schema_changes_after_run"
        ],
        "claim_scope": evaluation["claim_scope"],
        "formal_extraction_accuracy_claim_allowed": False,
        "accuracy_blocker": (
            "No independent field-level Gold annotation was used in this "
            "frozen execution audit."
        ),
        "expected_evaluation_papers": expected,
        "present_run_count": present,
        "all_expected_runs_present": present == expected,
        "status_counts": dict(sorted(status_counts.items())),
        "papers_with_model_ready_rows": sum(
            int(row.get("model_ready_row_count", 0) > 0)
            for row in paper_rows
        ),
        "extracted_record_count": extracted_records,
        "model_ready_row_count": model_ready_rows,
        "model_ready_record_fraction": (
            model_ready_rows / extracted_records
            if extracted_records
            else None
        ),
        "failure_mode_counts": dict(sorted(failure_modes.items())),
        "compiled_schema_hash": compiled["schema_hash"],
        "all_run_schema_hashes_match": schema_hashes
        == {compiled["schema_hash"]},
        "frozen_compiled_task_file_hash": current_compiled_hash,
        "frozen_compiled_task_hash_matches_freeze_audit": (
            current_compiled_hash
            == freeze_audit["frozen_compiled_task_hash"]
        ),
        "verified_import_hash_check_count": len(imported_hash_checks),
        "all_run_documents_match_verified_imports": (
            bool(imported_hash_checks) and all(imported_hash_checks)
        ),
        "frozen_execution_valid": (
            present == expected
            and schema_hashes == {compiled["schema_hash"]}
            and current_compiled_hash
            == freeze_audit["frozen_compiled_task_hash"]
            and bool(imported_hash_checks)
            and all(imported_hash_checks)
            and evaluation["used_for_tuning"] is False
            and evaluation["allows_core_changes_after_run"] is False
            and evaluation["allows_schema_changes_after_run"] is False
        ),
        "papers": paper_rows,
        "interpretation": (
            "The frozen v2 run measures whether an unchanged "
            "thermochemical task schema can produce traceable executable "
            "rows or abstain on new papers. It does not by itself measure "
            "field-level accuracy."
        ),
        "claim_boundary": (
            "This challenge can support a thermochemical task-transfer and "
            "reported-result-reproduction analysis under frozen code. It "
            "cannot support a claim of arbitrary solid-waste-paper "
            "generalization, cross-task data utility, or extraction "
            "accuracy without independent Gold evidence."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Audit frozen task-evaluation runs without changing the Agent "
            "core, prompt, page selection, unit rules, or task schema."
        )
    )
    parser.add_argument("--evaluation-config", required=True)
    parser.add_argument("--compiled-task", required=True)
    parser.add_argument("--runs-root", required=True)
    parser.add_argument("--import-manifest")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    audit = build_audit(
        Path(args.evaluation_config),
        Path(args.compiled_task),
        Path(args.runs_root),
        import_manifest_path=(
            Path(args.import_manifest)
            if args.import_manifest
            else None
        ),
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
