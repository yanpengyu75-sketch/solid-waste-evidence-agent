from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.cementitious_adapter import (
    METHODS,
    recompile_cementitious_output,
)


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "cementitious_extraction_development_manifest.csv"
)
RUN_ROOT = ROOT / "results/cementitious_development"


def _slug(value: str) -> str:
    return (
        value.replace("https://doi.org/", "")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
    )


def main() -> int:
    papers = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    rows = []
    for paper in papers:
        for method in sorted(METHODS):
            output = RUN_ROOT / _slug(paper["paper_id"]) / method
            result_path = output / "run_result.json"
            if not result_path.exists():
                continue
            result = recompile_cementitious_output(
                output,
                paper_id=paper["paper_id"],
            )
            rows.append(
                {
                    "paper_id": paper["paper_id"],
                    "method": method,
                    "status": result.status,
                    "compiled_rows": result.compiled_row_count,
                    "model_ready_rows": result.model_ready_row_count,
                }
            )
    report = {
        "status": "complete",
        "role": "downstream_adapter_development_recompile",
        "formal_validation": False,
        "papers": len({row["paper_id"] for row in rows}),
        "runs": len(rows),
        "status_counts": dict(
            sorted(Counter(row["status"] for row in rows).items())
        ),
        "model_ready_rows": sum(
            row["model_ready_rows"] for row in rows
        ),
        "representation": (
            "kg_m3_batch_mass_or_complete_mass_percent_v2"
        ),
        "rows": rows,
    }
    output = RUN_ROOT / "deterministic_recompile_audit.json"
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
