from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .cementitious_schema import CementitiousRunResult


def collect_cementitious_rows(
    run_root: str | Path,
    *,
    method: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    run_root = Path(run_root)
    rows = []
    statuses: dict[str, int] = {}
    papers_with_rows = set()
    run_count = 0
    for result_path in sorted(
        run_root.glob(f"*/{method}/run_result.json")
    ):
        run_count += 1
        result = CementitiousRunResult.model_validate_json(
            result_path.read_text(encoding="utf-8")
        )
        statuses[result.status] = statuses.get(result.status, 0) + 1
        if not result.dataset_rows_path:
            continue
        dataset_path = result_path.parent / "dataset_rows.json"
        if not dataset_path.exists():
            continue
        extracted = json.loads(dataset_path.read_text(encoding="utf-8"))
        for row in extracted:
            row = dict(row)
            row["method"] = method
            row["run_status"] = result.status
            row["source_run_result"] = str(result_path)
            rows.append(row)
            papers_with_rows.add(str(row.get("paper_id", "")))
    return rows, {
        "method": method,
        "runs": run_count,
        "status_counts": dict(sorted(statuses.items())),
        "rows": len(rows),
        "papers_with_rows": len(papers_with_rows),
        "model_ready_rows": sum(
            bool(row.get("model_ready")) for row in rows
        ),
    }
