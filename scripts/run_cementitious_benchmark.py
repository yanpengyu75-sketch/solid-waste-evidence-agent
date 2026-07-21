from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from solid_waste_lci_agent.cementitious_adapter import (
    METHODS,
    run_cementitious_extraction,
)
from solid_waste_lci_agent.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run extraction methods without exposing Gold at runtime."
    )
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument(
        "--methods",
        nargs="+",
        choices=sorted(METHODS),
        default=sorted(METHODS),
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--model-timeout", type=int, default=600)
    parser.add_argument("--max-papers", type=int, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows = list(csv.DictReader(args.manifest.open(encoding="utf-8-sig")))
    rows = [
        row
        for row in rows
        if row.get("included", "true").casefold() == "true"
        and row.get("source_path")
    ]
    if args.max_papers is not None:
        rows = rows[: args.max_papers]
    client = LLMClient(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout=args.model_timeout,
    )
    summary = []
    for method in args.methods:
        for row in rows:
            paper_id = row["paper_id"]
            output = (
                args.output_root
                / method
                / paper_id.replace("/", "_")
            )
            result = run_cementitious_extraction(
                ROOT / row["source_path"],
                output,
                method=method,
                client=client,
            )
            summary.append(
                {
                    "paper_id": paper_id,
                    "method": method,
                    "status": result.status,
                    "extracted_record_count": (
                        result.extracted_record_count
                    ),
                    "compiled_row_count": result.compiled_row_count,
                    "model_ready_row_count": (
                        result.model_ready_row_count
                    ),
                }
            )
    args.output_root.mkdir(parents=True, exist_ok=True)
    (args.output_root / "benchmark_run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
