from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = (
    ROOT / "configs/evidence_readiness_retrieval_pilot_v1.json"
)
DEFAULT_QUEUE = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_queue.csv"
)
DEFAULT_AUDIT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "retrieval_pilot_freeze_audit.json"
)


QUEUE_FIELDS = [
    "paper_id",
    "doi",
    "title",
    "process_family",
    "publication_year",
    "journal",
    "pdf_url",
    "oa_status",
    "repository_history_status",
    "pilot_role",
    "used_for_tuning",
    "eligible_for_formal_evaluation",
]


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _select_balanced(
    rows: list[dict[str, str]],
    *,
    count: int,
) -> list[dict[str, str]]:
    by_year: dict[int, deque[dict[str, str]]] = defaultdict(deque)
    for row in rows:
        by_year[int(row["publication_year"])].append(row)
    years = sorted(by_year, reverse=True)
    selected: list[dict[str, str]] = []
    while years and len(selected) < count:
        remaining: list[int] = []
        for year in years:
            if by_year[year] and len(selected) < count:
                selected.append(by_year[year].popleft())
            if by_year[year]:
                remaining.append(year)
        years = remaining
    return selected


def prepare_queue(
    config: dict[str, Any],
    source_rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    per_family = int(config["papers_per_process_family"])
    expected_families = int(config["expected_process_families"])
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    exclusion_counts: Counter[str] = Counter()
    for row in source_rows:
        if row["machine_triage_status"] != "include_candidate":
            exclusion_counts["machine_triage_not_include"] += 1
            continue
        if (
            row["repository_history_status"]
            != "not_found_in_repository_history"
        ):
            exclusion_counts["known_in_repository_history"] += 1
            continue
        if row["oa_status"] == "closed":
            exclusion_counts["oa_status_closed"] += 1
            continue
        pdf_url = row["publisher_pdf_url"] or row["oa_url"]
        if not pdf_url:
            exclusion_counts["no_open_url_in_metadata"] += 1
            continue
        copied = dict(row)
        copied["retrieval_url"] = pdf_url
        grouped[row["process_family"]].append(copied)

    queue: list[dict[str, Any]] = []
    family_counts: dict[str, int] = {}
    for family in sorted(grouped):
        selected = _select_balanced(
            grouped[family],
            count=per_family,
        )
        family_counts[family] = len(selected)
        for row in selected:
            queue.append(
                {
                    "paper_id": row["candidate_id"],
                    "doi": row["doi"],
                    "title": row["title"],
                    "process_family": family,
                    "publication_year": int(row["publication_year"]),
                    "journal": row["journal"],
                    "pdf_url": row["retrieval_url"],
                    "oa_status": row["oa_status"],
                    "repository_history_status": row[
                        "repository_history_status"
                    ],
                    "pilot_role": config["role"],
                    "used_for_tuning": True,
                    "eligible_for_formal_evaluation": False,
                }
            )
    expected = int(config["expected_papers"])
    audit = {
        "pilot_id": config["pilot_id"],
        "role": config["role"],
        "generated_at": "2026-07-16",
        "source_candidate_rows": len(source_rows),
        "queue_rows": len(queue),
        "expected_rows": expected,
        "expected_process_families": expected_families,
        "process_family_counts": family_counts,
        "publication_year_counts": dict(
            sorted(
                Counter(
                    str(row["publication_year"]) for row in queue
                ).items()
            )
        ),
        "oa_status_counts": dict(
            Counter(row["oa_status"] for row in queue)
        ),
        "exclusion_counts": dict(sorted(exclusion_counts.items())),
        "all_not_in_repository_history": all(
            row["repository_history_status"]
            == "not_found_in_repository_history"
            for row in queue
        ),
        "all_marked_development": all(
            row["pilot_role"] == "retrieval_pilot_development"
            and row["used_for_tuning"] is True
            and row["eligible_for_formal_evaluation"] is False
            for row in queue
        ),
        "freeze_valid": (
            len(queue) == expected
            and len(family_counts) == expected_families
            and all(count == per_family for count in family_counts.values())
        ),
        "formal_inclusion_completed": False,
        "claim_boundary": config["claim_boundary"],
    }
    return queue, audit


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Freeze a small balanced open-fulltext retrieval pilot from the "
            "300-paper metadata pool without making inclusion decisions."
        )
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--queue", default=str(DEFAULT_QUEUE))
    parser.add_argument("--audit", default=str(DEFAULT_AUDIT))
    args = parser.parse_args()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    config = _json(config_path)
    source_path = ROOT / config["source_manifest"]
    with source_path.open(encoding="utf-8-sig", newline="") as stream:
        source_rows = list(csv.DictReader(stream))
    queue, audit = prepare_queue(config, source_rows)
    queue_path = Path(args.queue)
    if not queue_path.is_absolute():
        queue_path = ROOT / queue_path
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=QUEUE_FIELDS)
        writer.writeheader()
        writer.writerows(queue)
    audit_path = Path(args.audit)
    if not audit_path.is_absolute():
        audit_path = ROOT / audit_path
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
