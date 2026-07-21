from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def build_manifest_rows(
    *,
    queue_rows: list[dict[str, str]],
    batch_audit: dict[str, Any],
    packet_root: Path,
    max_claims: int,
) -> list[dict[str, Any]]:
    queue = {row["paper_id"]: row for row in queue_rows}
    rows = []
    for run in batch_audit["papers"]:
        if run["status"] != "completed":
            continue
        paper_id = run["paper_id"]
        source = queue[paper_id]
        packet = _json(
            packet_root / paper_id / "decision_question_packet.json"
        )
        if not packet.get("machine_provisional_not_gold"):
            raise RuntimeError(
                f"packet is not marked machine provisional: {paper_id}"
            )
        if not packet.get("evidence") or not all(
            item.get("verified") is True
            for item in packet["evidence"]
        ):
            raise RuntimeError(
                f"completed packet lacks verified evidence: {paper_id}"
            )
        rows.append(
            {
                "paper_id": paper_id,
                "doi": source["doi"],
                "title": source["title"],
                "process_family": source["process_family"],
                "source_path": source["source_path"],
                "source_sha256": source["source_sha256"],
                "scientific_question": packet["scientific_question"],
                "decision_type": packet["decision_type"],
                "max_claims": int(max_claims),
                "machine_provisional_reference_not_gold": True,
            }
        )
    return rows


def main() -> int:
    config = _json(CONFIG)
    queue_path = ROOT / config["construction_queue"]
    batch_path = ROOT / config["question_batch_audit"]
    packet_root = ROOT / config["question_packet_root"]
    manifest_path = ROOT / config["agent_input_manifest"]
    freeze_path = ROOT / config["agent_input_freeze_audit"]
    output_root = ROOT / config["method_output_root"]
    method_audit = ROOT / config["method_batch_audit"]
    evaluation = ROOT / config["machine_provisional_evaluation"]

    rows = build_manifest_rows(
        queue_rows=_csv(queue_path),
        batch_audit=_json(batch_path),
        packet_root=packet_root,
        max_claims=int(config["max_claims"]),
    )
    allowed = list(config["input_manifest_allowed_fields"])
    forbidden = set(config["input_manifest_forbidden_fields"])
    if not rows:
        raise RuntimeError("no completed decision packets")
    if any(set(row) != set(allowed) for row in rows):
        raise RuntimeError("Agent input row fields do not match allowlist")
    if any(forbidden & set(row) for row in rows):
        raise RuntimeError("forbidden Reference field in Agent input")
    if len({row["paper_id"] for row in rows}) != len(rows):
        raise RuntimeError("duplicate paper_id in Agent input")
    for row in rows:
        source = ROOT / str(row["source_path"])
        if _sha(source) != row["source_sha256"]:
            raise RuntimeError(
                f"source hash mismatch: {row['paper_id']}"
            )

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=allowed)
        writer.writeheader()
        writer.writerows(rows)

    outputs_absent = not any(
        path.exists() for path in (output_root, method_audit, evaluation)
    )
    report = {
        "audit_id": "decision_agent_input_freeze_v1",
        "generated_at": config["designed_at"],
        "question_batch_audit_sha256": _sha(batch_path),
        "agent_input_manifest": config["agent_input_manifest"],
        "agent_input_manifest_sha256": _sha(manifest_path),
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "decision_type_counts": {
            decision_type: sum(
                row["decision_type"] == decision_type for row in rows
            )
            for decision_type in sorted(
                {str(row["decision_type"]) for row in rows}
            )
        },
        "allowed_fields": allowed,
        "forbidden_fields_absent": all(
            not forbidden & set(row) for row in rows
        ),
        "all_source_hashes_match": True,
        "only_completed_question_packets": True,
        "outputs_absent_before_first_method_call": outputs_absent,
        "machine_provisional_reference_not_gold": True,
        "used_for_tuning": False,
        "formal_accuracy_claim_allowed": False,
        "freeze_valid": outputs_absent,
        "claim_boundary": config["claim_boundary"],
    }
    freeze_path.parent.mkdir(parents=True, exist_ok=True)
    freeze_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
