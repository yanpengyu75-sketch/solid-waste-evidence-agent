from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.cementitious_schema import (
    CementitiousRunResult,
)


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results/cementitious_development"


def main() -> int:
    migrated = 0
    for result_path in sorted(RUNS.glob("**/run_result.json")):
        run = json.loads(result_path.read_text(encoding="utf-8"))
        extraction_path = result_path.parent / "extraction.json"
        rows_path = result_path.parent / "dataset_rows.json"
        extraction = (
            json.loads(extraction_path.read_text(encoding="utf-8"))
            if extraction_path.exists()
            else {"records": []}
        )
        rows = (
            json.loads(rows_path.read_text(encoding="utf-8"))
            if rows_path.exists()
            else []
        )
        run["extracted_record_count"] = len(extraction.get("records", []))
        run["compiled_row_count"] = len(rows)
        run["model_ready_row_count"] = sum(
            bool(row.get("model_ready")) for row in rows
        )
        run.pop("record_count", None)
        run.pop("model_ready_rows", None)
        for event in run.get("audit_log", []):
            if event.get("event") == "compile_dataset":
                if "rows" in event:
                    event["compiled_rows"] = event.pop("rows")
                if "model_ready_rows" in event:
                    event["model_ready_row_count"] = event.pop(
                        "model_ready_rows"
                    )
        validated = CementitiousRunResult.model_validate(run)
        result_path.write_text(
            json.dumps(
                validated.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        migrated += 1
    print(f"migrated cementitious run results: {migrated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
