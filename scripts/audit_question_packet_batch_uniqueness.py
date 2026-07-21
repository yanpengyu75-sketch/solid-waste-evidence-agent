from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.question_uniqueness import (
    audit_packet_uniqueness,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Prospectively screen completed question packets for a unique "
            "same-metric numeric answer before any tested Agent run."
        )
    )
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--packet-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    manifest_path = ROOT / args.manifest
    packet_root = ROOT / args.packet_root
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    papers = []
    for row in rows:
        run_path = (
            packet_root
            / row["paper_id"]
            / "question_packet_run_result.json"
        )
        packet_path = (
            packet_root / row["paper_id"] / "question_packet.json"
        )
        if not run_path.exists():
            papers.append(
                {
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "process_family": row["process_family"],
                    "status": "not_run",
                    "eligible_for_agent_input_freeze": False,
                }
            )
            continue
        run = json.loads(run_path.read_text(encoding="utf-8"))
        if run["status"] != "completed" or not packet_path.exists():
            papers.append(
                {
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "process_family": row["process_family"],
                    "status": f"packet_{run['status']}",
                    "eligible_for_agent_input_freeze": False,
                }
            )
            continue
        audit = audit_packet_uniqueness(
            ROOT / row["local_path"],
            packet_path,
        )
        papers.append(
            {
                "paper_id": row["paper_id"],
                "doi": row["doi"],
                "process_family": row["process_family"],
                **audit,
                "eligible_for_agent_input_freeze": (
                    audit["status"] == "unique_numeric_candidate"
                ),
            }
        )
    counts = Counter(row["status"] for row in papers)
    eligible = [
        row
        for row in papers
        if row["eligible_for_agent_input_freeze"]
    ]
    report = {
        "audit_id": "prospective_question_anchor_uniqueness_v1",
        "run_timing": "before_tested_agent_execution",
        "paper_count": len(rows),
        "status_counts": dict(sorted(counts.items())),
        "eligible_packet_count": len(eligible),
        "eligible_process_family_count": len(
            {row["process_family"] for row in eligible}
        ),
        "machine_provisional_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "papers": papers,
        "interpretation": (
            "The precheck establishes only that a machine-provisional scalar "
            "or range question has one deterministic same-metric numeric "
            "candidate under its frozen semantic signature. It is not a "
            "human Gold annotation and cannot support an accuracy claim."
        ),
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
