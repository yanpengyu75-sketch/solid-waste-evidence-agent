from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.cementitious_schema import (
    CementitiousRunResult,
)


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results/cementitious_development"
OUTPUT = RUNS / "development_run_audit.json"


def main() -> int:
    rows = []
    for path in sorted(RUNS.glob("**/run_result.json")):
        run = CementitiousRunResult.model_validate_json(
            path.read_text(encoding="utf-8")
        )
        rows.append(
            {
                "run_result": str(path.relative_to(ROOT)),
                "status": run.status,
                "extracted_record_count": run.extracted_record_count,
                "compiled_row_count": run.compiled_row_count,
                "model_ready_row_count": run.model_ready_row_count,
                "abstention_reason": run.abstention_reason,
                "review_items": run.review_items,
            }
        )
    audit = {
        "role": "cementitious_extraction_development_only",
        "formal_validation": False,
        "rq1_supported": False,
        "rq3_supported": False,
        "runs": len(rows),
        "status_counts": dict(
            sorted(Counter(row["status"] for row in rows).items())
        ),
        "total_extracted_records": sum(
            row["extracted_record_count"] for row in rows
        ),
        "total_compiled_rows": sum(
            row["compiled_row_count"] for row in rows
        ),
        "total_model_ready_rows": sum(
            row["model_ready_row_count"] for row in rows
        ),
        "interpretation": (
            "These are adapter-development failure checks, not extraction "
            "accuracy results. needs_review is not counted as completed."
        ),
        "run_details": rows,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
