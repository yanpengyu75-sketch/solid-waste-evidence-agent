from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_anchor import (
    summarize_decision_anchor_candidates,
)
from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/decision_preservation_anchor_precheck_v1.json"
)


FIELDS = [
    "queue_rank",
    "family_rank",
    "paper_id",
    "doi",
    "title",
    "process_family",
    "source_path",
    "source_sha256",
    "provisional_decision_type",
    "provisional_page",
    "provisional_quote",
    "anchor_score",
    "top_score_margin",
    "anchor_is_unique_by_score",
    "candidate_span_count",
    "role",
    "used_for_tuning",
    "eligible_for_agent_input",
    "machine_provisional_not_gold",
]


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _balanced_select(
    candidates: list[dict[str, Any]],
    *,
    target: int,
    minimum_per_family: int,
) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        grouped[candidate["process_family"]].append(candidate)
    for family in grouped:
        grouped[family] = sorted(
            grouped[family],
            key=lambda item: (
                -int(item["anchor_score"]),
                -int(item["top_score_margin"]),
                int(item["verified_rank"]),
            ),
        )

    selected = []
    selected_ids: set[str] = set()
    for round_index in range(minimum_per_family):
        for family in sorted(grouped):
            if len(grouped[family]) <= round_index:
                continue
            item = grouped[family][round_index]
            selected.append(item)
            selected_ids.add(item["paper_id"])
    remainder = sorted(
        [
            item
            for items in grouped.values()
            for item in items
            if item["paper_id"] not in selected_ids
        ],
        key=lambda item: (
            -int(item["anchor_score"]),
            -int(item["top_score_margin"]),
            int(item["verified_rank"]),
        ),
    )
    selected.extend(remainder[: max(0, target - len(selected))])
    return selected[:target]


def main() -> int:
    config = _json(CONFIG)
    source_path = ROOT / config["source_manifest"]
    with source_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        source_rows = list(csv.DictReader(stream))
    paper_root = ROOT / config["paper_audit_root"]
    candidates = []
    status_counts: Counter[str] = Counter()
    for index, row in enumerate(source_rows, start=1):
        source = ROOT / row["source_path"]
        if _sha(source) != row["source_sha256"]:
            raise RuntimeError(f"source hash mismatch: {row['paper_id']}")
        document = ingest_document(source)
        summary = summarize_decision_anchor_candidates(document)
        status_counts[summary["status"]] += 1
        paper_audit = {
            "paper_id": row["paper_id"],
            "doi": row["doi"],
            "title": row["title"],
            "process_family": row["process_family"],
            "source_path": row["source_path"],
            "source_sha256": row["source_sha256"],
            **summary,
            "machine_provisional_not_gold": True,
            "eligible_for_agent_input": False,
            "used_for_tuning": False,
        }
        paper_path = paper_root / f"{row['paper_id']}.json"
        paper_path.parent.mkdir(parents=True, exist_ok=True)
        paper_path.write_text(
            json.dumps(paper_audit, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        top = summary["top_anchor"]
        if (
            top is not None
            and int(top["score"]) >= int(config["minimum_anchor_score"])
        ):
            candidates.append(
                {
                    **row,
                    "provisional_decision_type": top["decision_type"],
                    "provisional_page": top["page"],
                    "provisional_quote": top["quote"],
                    "anchor_score": top["score"],
                    "top_score_margin": summary["top_score_margin"],
                    "anchor_is_unique_by_score": summary[
                        "anchor_is_unique_by_score"
                    ],
                    "candidate_span_count": summary[
                        "candidate_span_count"
                    ],
                }
            )
        print(
            f"[{index}/{len(source_rows)}] {row['paper_id']}: "
            f"{summary['status']}",
            flush=True,
        )

    selected = _balanced_select(
        candidates,
        target=int(config["target_item_construction_queue"]),
        minimum_per_family=int(
            config["minimum_per_available_process_family"]
        ),
    )
    family_ranks: Counter[str] = Counter()
    output_rows = []
    for rank, item in enumerate(selected, start=1):
        family_ranks[item["process_family"]] += 1
        output_rows.append(
            {
                "queue_rank": rank,
                "family_rank": family_ranks[item["process_family"]],
                "paper_id": item["paper_id"],
                "doi": item["doi"],
                "title": item["title"],
                "process_family": item["process_family"],
                "source_path": item["source_path"],
                "source_sha256": item["source_sha256"],
                "provisional_decision_type": item[
                    "provisional_decision_type"
                ],
                "provisional_page": item["provisional_page"],
                "provisional_quote": item["provisional_quote"],
                "anchor_score": item["anchor_score"],
                "top_score_margin": item["top_score_margin"],
                "anchor_is_unique_by_score": item[
                    "anchor_is_unique_by_score"
                ],
                "candidate_span_count": item["candidate_span_count"],
                "role": "decision_item_construction_candidate",
                "used_for_tuning": False,
                "eligible_for_agent_input": False,
                "machine_provisional_not_gold": True,
            }
        )
    queue_path = ROOT / config["item_construction_queue"]
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output_rows)
    selected_family_counts = Counter(
        row["process_family"] for row in output_rows
    )
    audit = {
        "audit_id": "decision_preservation_anchor_precheck_v1",
        "generated_at": config["designed_at"],
        "source_paper_count": len(source_rows),
        "status_counts": dict(sorted(status_counts.items())),
        "minimum_anchor_score": config["minimum_anchor_score"],
        "eligible_anchor_candidate_count": len(candidates),
        "item_construction_queue_count": len(output_rows),
        "target_item_construction_queue": config[
            "target_item_construction_queue"
        ],
        "selected_process_family_counts": dict(
            sorted(selected_family_counts.items())
        ),
        "machine_provisional_not_gold": True,
        "eligible_for_agent_input": False,
        "used_for_tuning": False,
        "source_manifest_sha256": _sha(source_path),
        "item_construction_queue_sha256": _sha(queue_path),
        "precheck_valid": (
            len(output_rows)
            == int(config["target_item_construction_queue"])
            and all(
                int(row["anchor_score"])
                >= int(config["minimum_anchor_score"])
                for row in output_rows
            )
        ),
        "claim_boundary": config["claim_boundary"],
    }
    audit_path = ROOT / config["batch_audit"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["precheck_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
