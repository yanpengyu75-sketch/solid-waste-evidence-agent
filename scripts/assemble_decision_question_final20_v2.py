from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v2.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    config = _json(CONFIG)
    sources = [
        {
            "selection_group": "initial_completed",
            "queue": (
                ROOT
                / "data/corpus/decision_preservation_v1"
                / "decision_item_construction_queue_v1.csv"
            ),
            "audit": (
                ROOT
                / "results/decision_preservation_v1"
                / "decision_question_packet_batch_audit.json"
            ),
            "packet_root": (
                ROOT
                / "results/decision_preservation_v1"
                / "decision_question_packets"
            ),
            "rank_field": "queue_rank",
            "limit": 12,
        },
        {
            "selection_group": "supplement_completed",
            "queue": (
                ROOT
                / "data/corpus/decision_preservation_v1"
                / "decision_item_construction_supplement_queue_v1.csv"
            ),
            "audit": (
                ROOT
                / "results/decision_preservation_v1"
                / "decision_question_packet_supplement_batch_audit_v1.json"
            ),
            "packet_root": (
                ROOT
                / "results/decision_preservation_v1"
                / "decision_question_packets_supplement_v1"
            ),
            "rank_field": "supplement_rank",
            "limit": 7,
        },
        {
            "selection_group": "twentieth_candidate_v2",
            "queue": (
                ROOT
                / "data/corpus/decision_preservation_v1"
                / "decision_question_twentieth_candidate_v2.csv"
            ),
            "audit": (
                ROOT
                / "results/decision_preservation_v1"
                / "decision_question_twentieth_candidate_audit_v2.json"
            ),
            "packet_root": (
                ROOT
                / "results/decision_preservation_v1"
                / "decision_question_packets_twentieth_candidate_v2"
            ),
            "rank_field": "candidate_rank",
            "limit": 1,
        },
    ]

    selected: list[dict[str, Any]] = []
    source_audits = []
    for source in sources:
        queue_rows = _csv(source["queue"])
        by_id = {row["paper_id"]: row for row in queue_rows}
        audit = _json(source["audit"])
        if source["selection_group"] == "twentieth_candidate_v2":
            runs = [audit["result"] | {"paper_id": audit["paper_id"]}]
        else:
            runs = audit["papers"]
        completed = sorted(
            (
                by_id[run["paper_id"]]
                for run in runs
                if run["status"] == "completed"
            ),
            key=lambda row: int(row[source["rank_field"]]),
        )
        completed = completed[: int(source["limit"])]
        if len(completed) != int(source["limit"]):
            raise RuntimeError(
                f"{source['selection_group']} completed count mismatch"
            )
        for row in completed:
            packet_path = (
                source["packet_root"]
                / row["paper_id"]
                / "decision_question_packet.json"
            )
            run_path = (
                source["packet_root"]
                / row["paper_id"]
                / "decision_question_run_result.json"
            )
            packet = _json(packet_path)
            if not packet.get("machine_provisional_not_gold"):
                raise RuntimeError(
                    f"packet is not machine provisional: {row['paper_id']}"
                )
            if not packet.get("evidence") or not all(
                evidence.get("verified") is True
                for evidence in packet["evidence"]
            ):
                raise RuntimeError(
                    f"packet evidence is not verified: {row['paper_id']}"
                )
            selected.append(
                {
                    "final_rank": len(selected) + 1,
                    "selection_group": source["selection_group"],
                    "source_rank": int(row[source["rank_field"]]),
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "title": row["title"],
                    "process_family": row["process_family"],
                    "source_path": row["source_path"],
                    "source_sha256": row["source_sha256"],
                    "packet_source_path": str(
                        packet_path.relative_to(ROOT)
                    ),
                    "packet_source_sha256": _sha(packet_path),
                    "run_source_path": str(run_path.relative_to(ROOT)),
                    "run_source_sha256": _sha(run_path),
                    "machine_provisional_not_gold": True,
                    "used_for_tuning": False,
                }
            )
        source_audits.append(
            {
                "selection_group": source["selection_group"],
                "queue": str(source["queue"].relative_to(ROOT)),
                "queue_sha256": _sha(source["queue"]),
                "audit": str(source["audit"].relative_to(ROOT)),
                "audit_sha256": _sha(source["audit"]),
                "selected_count": len(completed),
            }
        )

    expected = int(config["expected_item_count"])
    if len(selected) != expected:
        raise RuntimeError(
            f"final item count {len(selected)} != expected {expected}"
        )
    if len({row["paper_id"] for row in selected}) != expected:
        raise RuntimeError("duplicate paper_id in final 20")

    packet_root = ROOT / config["question_packet_root"]
    if packet_root.exists():
        raise RuntimeError("final20 packet root already exists")
    for row in selected:
        destination = packet_root / row["paper_id"]
        destination.mkdir(parents=True, exist_ok=False)
        shutil.copy2(
            ROOT / row["packet_source_path"],
            destination / "decision_question_packet.json",
        )
        shutil.copy2(
            ROOT / row["run_source_path"],
            destination / "decision_question_run_result.json",
        )

    queue_fields = [
        "final_rank",
        "selection_group",
        "source_rank",
        "paper_id",
        "doi",
        "title",
        "process_family",
        "source_path",
        "source_sha256",
        "machine_provisional_not_gold",
        "used_for_tuning",
    ]
    queue_rows = [
        {field: row[field] for field in queue_fields}
        for row in selected
    ]
    queue_path = ROOT / config["construction_queue"]
    _write_csv(queue_path, queue_rows)

    papers = [
        {
            "final_rank": row["final_rank"],
            "selection_group": row["selection_group"],
            "paper_id": row["paper_id"],
            "doi": row["doi"],
            "process_family": row["process_family"],
            "status": "completed",
            "source_sha256": row["source_sha256"],
            "packet_sha256": _sha(
                packet_root
                / row["paper_id"]
                / "decision_question_packet.json"
            ),
            "machine_provisional_not_gold": True,
        }
        for row in selected
    ]
    audit = {
        "audit_id": "decision_question_packet_final20_v2",
        "generated_at": config["designed_at"],
        "paper_count": len(papers),
        "expected_item_count": expected,
        "status_counts": {"completed": len(papers)},
        "process_family_count": len(
            {row["process_family"] for row in selected}
        ),
        "source_selection_audits": source_audits,
        "selection_rule": (
            "Use all 12 completed initial packets, the first seven completed "
            "supplement packets by supplement_rank, and the completed "
            "predeclared Science Advances twentieth candidate. No answer "
            "content is used for selection."
        ),
        "reference_answer_inspected_for_selection": False,
        "used_for_tuning": False,
        "machine_provisional_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "papers": papers,
        "claim_boundary": config["claim_boundary"],
    }
    audit_path = ROOT / config["question_batch_audit"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
