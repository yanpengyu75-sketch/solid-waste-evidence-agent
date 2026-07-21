from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QUEUE = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_queue.csv"
)
DOWNLOAD = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_download_manifest.csv"
)
OUTPUT = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "question_packet_development_manifest.csv"
)
AUDIT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "question_packet_development_manifest_audit.json"
)


FIELDS = [
    "paper_id",
    "doi",
    "title",
    "process_family",
    "local_path",
    "sha256",
    "used_for_tuning",
    "eligible_for_formal_evaluation",
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    with QUEUE.open(encoding="utf-8-sig", newline="") as stream:
        queue = {
            row["paper_id"]: row for row in csv.DictReader(stream)
        }
    with DOWNLOAD.open(encoding="utf-8-sig", newline="") as stream:
        downloads = list(csv.DictReader(stream))
    rows = []
    errors = []
    for item in downloads:
        if item["download_verification"] != "verified_pdf":
            continue
        meta = queue.get(item["paper_id"])
        if meta is None:
            errors.append(f"download_not_in_queue:{item['paper_id']}")
            continue
        source = ROOT / item["local_path"]
        if not source.exists() or _sha(source) != item["sha256"]:
            errors.append(f"source_hash_mismatch:{item['paper_id']}")
            continue
        rows.append(
            {
                "paper_id": item["paper_id"],
                "doi": item["doi"],
                "title": item["title"],
                "process_family": meta["process_family"],
                "local_path": item["local_path"],
                "sha256": item["sha256"],
                "used_for_tuning": True,
                "eligible_for_formal_evaluation": False,
            }
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    audit = {
        "audit_id": "question_packet_development_manifest_v1",
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "all_used_for_tuning": all(
            row["used_for_tuning"] is True for row in rows
        ),
        "eligible_for_formal_evaluation": False,
        "error_count": len(errors),
        "errors": errors,
    }
    AUDIT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
