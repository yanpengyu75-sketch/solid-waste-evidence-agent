from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.task_compiler import load_task_spec
from solid_waste_lci_agent.task_discovery import (
    build_task_availability_audit,
    discover_task_candidates,
    write_task_discovery,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Build a metadata-only availability audit for one open-world "
            "literature-to-model task."
        )
    )
    parser.add_argument("--task", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--per-query", type=int, default=100)
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--max-retries", type=int, default=1)
    args = parser.parse_args()
    spec = load_task_spec(ROOT / args.task)
    records, query_counts, query_errors = discover_task_candidates(
        spec,
        per_page=args.per_query,
        delay_seconds=args.delay,
        openalex_max_retries=args.max_retries,
    )
    audit = build_task_availability_audit(
        spec, records, query_counts, query_errors
    )
    write_task_discovery(ROOT / args.output_dir, records, audit)
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
