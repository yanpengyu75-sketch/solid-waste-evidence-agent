from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Audit development-only task-conditioned Agent runs without "
            "promoting them to formal evaluation."
        )
    )
    parser.add_argument("--pilot-config", required=True)
    parser.add_argument("--compiled-task", required=True)
    parser.add_argument("--runs-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    pilot = read_json(Path(args.pilot_config))
    compiled = read_json(Path(args.compiled_task))
    runs_root = Path(args.runs_root)
    paper_rows: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    failure_modes: Counter[str] = Counter()
    schema_hashes: set[str] = set()

    for paper in pilot["papers"]:
        paper_id = paper["paper_id"]
        run_dir = runs_root / paper_id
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
        schema_hashes.add(run_compiled["schema_hash"])
        status_counts[result["status"]] += 1
        for item in result["review_items"]:
            if "unverified quote" in item:
                failure_modes["unverified_quote"] += 1
            elif "model needs_review" in item:
                failure_modes["model_needs_review"] += 1
            elif "missing or unsupported required fields" in item:
                failure_modes["missing_required_field"] += 1
            elif "cannot convert" in item or "not numeric" in item:
                failure_modes["unit_or_numeric_error"] += 1
            else:
                failure_modes["other_review_item"] += 1
        reported = 0
        verified_reported = 0
        needs_review = 0
        not_reported = 0
        for record in extraction["records"]:
            for field in record["fields"]:
                if field["status"] == "reported":
                    reported += 1
                    if field["evidence"]["verified"]:
                        verified_reported += 1
                elif field["status"] == "needs_review":
                    needs_review += 1
                else:
                    not_reported += 1
        paper_rows.append(
            {
                "paper_id": paper_id,
                "doi": paper["doi"],
                "run_present": True,
                "status": result["status"],
                "schema_hash": run_compiled["schema_hash"],
                "extracted_record_count": result["extracted_record_count"],
                "model_ready_row_count": result["model_ready_row_count"],
                "reported_field_count": reported,
                "verified_reported_field_count": verified_reported,
                "needs_review_field_count": needs_review,
                "not_reported_field_count": not_reported,
                "review_item_count": len(result["review_items"]),
            }
        )

    expected = len(pilot["papers"])
    present = sum(bool(row["run_present"]) for row in paper_rows)
    extracted_records = sum(
        int(row.get("extracted_record_count", 0)) for row in paper_rows
    )
    model_ready_rows = sum(
        int(row.get("model_ready_row_count", 0)) for row in paper_rows
    )
    summary = {
        "pilot_id": pilot["pilot_id"],
        "task_id": compiled["task_id"],
        "role": pilot["role"],
        "used_for_tuning": pilot["used_for_tuning"],
        "eligible_for_formal_evaluation": pilot[
            "eligible_for_formal_evaluation"
        ],
        "formal_performance_claim_allowed": False,
        "formal_freeze_status": compiled["formal_freeze_status"],
        "compiled_schema_hash": compiled["schema_hash"],
        "expected_development_papers": expected,
        "present_run_count": present,
        "all_expected_runs_present": present == expected,
        "all_schema_hashes_match": schema_hashes == {
            compiled["schema_hash"]
        },
        "pilot_execution_complete": (
            present == expected
            and all(
                row.get("status") not in {"failed"}
                for row in paper_rows
                if row["run_present"]
            )
        ),
        "status_counts": dict(sorted(status_counts.items())),
        "extracted_record_count": extracted_records,
        "model_ready_row_count": model_ready_rows,
        "model_ready_record_fraction": (
            model_ready_rows / extracted_records
            if extracted_records
            else None
        ),
        "failure_mode_counts": dict(sorted(failure_modes.items())),
        "accepted_model_induced_fields": [
            {
                "field_id": item["field_id"],
                "canonical_unit": item["canonical_unit"],
                "observed_unit_variants": item.get(
                    "observed_unit_variants", []
                ),
                "verified_support_documents": item[
                    "verified_support_documents"
                ],
            }
            for item in compiled["corpus_signal"]["model_proposal_audit"]
            if item["accepted"]
        ],
        "papers": paper_rows,
        "claim_boundary": (
            "These papers are task-schema development and tuning artifacts. "
            "They demonstrate executable workflow behavior and failure modes, "
            "not unseen generalization or formal extraction accuracy."
        ),
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
