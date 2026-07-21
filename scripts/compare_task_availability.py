from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def rank_key(audit: dict) -> tuple[int, int, int, int]:
    return (
        int(audit.get("high_priority_candidates") or 0),
        int(audit.get("high_priority_with_open_pdf_metadata") or 0),
        int(audit.get("high_priority_with_abstract") or 0),
        1 if audit.get("query_completion") == "complete" else 0,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare metadata-only availability audits across tasks."
    )
    parser.add_argument(
        "--audit",
        action="append",
        required=True,
        help="Availability audit JSON; may be repeated",
    )
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    audits = [
        json.loads((ROOT / path).read_text(encoding="utf-8"))
        for path in args.audit
    ]
    ranked = sorted(audits, key=rank_key, reverse=True)
    rows = [
        {
            "rank": index,
            "task_id": audit["task_id"],
            "query_completion": audit["query_completion"],
            "unique_metadata_records": audit["unique_metadata_records"],
            "high_priority_candidates": audit[
                "high_priority_candidates"
            ],
            "high_priority_with_open_pdf_metadata": audit[
                "high_priority_with_open_pdf_metadata"
            ],
            "high_priority_with_abstract": audit[
                "high_priority_with_abstract"
            ],
            "formal_task_freeze_allowed": False,
        }
        for index, audit in enumerate(ranked, start=1)
    ]
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "pilot_priority_only_not_formal_task_freeze",
        "ranking_basis": [
            "high_priority_metadata_candidates",
            "open_pdf_metadata",
            "abstract_availability",
            "query_completion",
        ],
        "tasks": rows,
        "recommended_first_fulltext_pilot": (
            rows[0]["task_id"] if rows else None
        ),
        "interpretation": (
            "The ranking only prioritizes the next full-text availability "
            "audit. It does not establish formal inclusion, sufficient sample "
            "size, task feasibility, or unseen transfer."
        ),
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
