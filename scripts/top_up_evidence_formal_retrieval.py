from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.oa_fulltext import (
    retrieve_open_pdf,
    safe_pdf_name,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESERVE = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_retrieval_reserve.csv"
)
DEFAULT_PRIMARY_DOWNLOAD = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_download_manifest.csv"
)
DEFAULT_OUTPUT_DIR = (
    ROOT / "data/corpus/fulltext/evidence_readiness_v3/formal_retrieval"
)
DEFAULT_MANIFEST = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_topup_manifest.csv"
)
DEFAULT_SUMMARY = (
    ROOT / "results/evidence_readiness_v3/formal_topup_audit.json"
)
DEFAULT_FREEZE_AUDIT = (
    ROOT / "results/evidence_readiness_v3/formal_freeze_audit.json"
)


RESULT_FIELDS = [
    "paper_id",
    "doi",
    "title",
    "oa_metadata_claim",
    "status",
    "download_verification",
    "retrieval_method",
    "resolved_url",
    "local_path",
    "bytes",
    "sha256",
    "error",
    "attempt_log",
    "access_classification",
    "read_status",
]


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def validate_existing_prefix(
    reserve_rows: list[dict[str, str]],
    existing_rows: list[dict[str, str]],
) -> None:
    reserve_ids = [row["paper_id"] for row in reserve_rows]
    existing_ids = [row["paper_id"] for row in existing_rows]
    if existing_ids != reserve_ids[: len(existing_ids)]:
        raise ValueError(
            "existing top-up manifest is not a prefix of the frozen reserve"
        )


def _verified(rows: list[dict[str, str]]) -> int:
    return sum(
        row["download_verification"] == "verified_pdf" for row in rows
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Attempt the prospectively frozen reserve in rank order and stop "
            "as soon as the formal verified-fulltext target is reached."
        )
    )
    parser.add_argument("--reserve", default=str(DEFAULT_RESERVE))
    parser.add_argument(
        "--primary-download",
        default=str(DEFAULT_PRIMARY_DOWNLOAD),
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--summary", default=str(DEFAULT_SUMMARY))
    parser.add_argument(
        "--freeze-audit",
        default=str(DEFAULT_FREEZE_AUDIT),
    )
    parser.add_argument("--target", type=int, default=101)
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args()

    reserve_path = _resolve(args.reserve)
    primary_path = _resolve(args.primary_download)
    output_dir = _resolve(args.output_dir)
    manifest_path = _resolve(args.manifest)
    summary_path = _resolve(args.summary)
    freeze_path = _resolve(args.freeze_audit)

    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    if _sha(reserve_path) != freeze["reserve_manifest_sha256"]:
        raise RuntimeError("frozen reserve hash mismatch")
    formal_manifest = ROOT / freeze["formal_manifest_path"]
    if _sha(formal_manifest) != freeze["formal_manifest_sha256"]:
        raise RuntimeError("frozen primary manifest hash mismatch")

    primary_rows = _rows(primary_path)
    reserve_rows = _rows(reserve_path)
    existing_rows = _rows(manifest_path) if manifest_path.exists() else []
    validate_existing_prefix(reserve_rows, existing_rows)
    primary_verified = _verified(primary_rows)
    results = list(existing_rows)
    cumulative_verified = primary_verified + _verified(results)

    for index in range(len(results), len(reserve_rows)):
        if cumulative_verified >= args.target:
            break
        row = reserve_rows[index]
        destination = output_dir / safe_pdf_name(row["paper_id"])
        result = retrieve_open_pdf(
            paper_id=row["paper_id"],
            doi=row["doi"],
            primary_pdf_url=row["pdf_url"],
            destination=destination,
        )
        item: dict[str, Any] = {
            "paper_id": row["paper_id"],
            "doi": row["doi"],
            "title": row["title"],
            "oa_metadata_claim": "open",
            "status": result["status"],
            "download_verification": result["download_verification"],
            "retrieval_method": result["retrieval_method"],
            "resolved_url": result["resolved_url"],
            "local_path": (
                str(destination.relative_to(ROOT))
                if destination.exists()
                else ""
            ),
            "bytes": result["bytes"],
            "sha256": result["sha256"],
            "error": result["error"],
            "attempt_log": json.dumps(
                result["attempt_log"],
                ensure_ascii=False,
            ),
            "access_classification": "not_assessed_as_paywall",
            "read_status": "not_read",
        }
        results.append(item)
        if item["download_verification"] == "verified_pdf":
            cumulative_verified += 1
        print(
            f"[reserve {index + 1}/{len(reserve_rows)}] "
            f"{row['paper_id']}: {item['download_verification']}; "
            f"cumulative_verified={cumulative_verified}/{args.target}",
            flush=True,
        )
        if args.delay:
            time.sleep(args.delay)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(results)
    counts = Counter(row["download_verification"] for row in results)
    summary = {
        "audit_id": "evidence_readiness_formal_topup_v1",
        "generated_at": "2026-07-16",
        "target_verified_fulltexts": args.target,
        "primary_attempted": len(primary_rows),
        "primary_verified_pdf": primary_verified,
        "reserve_attempted": len(results),
        "reserve_verified_pdf": counts.get("verified_pdf", 0),
        "reserve_verification_counts": dict(sorted(counts.items())),
        "cumulative_verified_pdf": cumulative_verified,
        "target_reached": cumulative_verified >= args.target,
        "reserve_is_frozen_prefix": True,
        "last_reserve_rank_attempted": len(results),
        "remaining_unattempted_reserve": len(reserve_rows) - len(results),
        "formal_manifest_sha256": freeze["formal_manifest_sha256"],
        "reserve_manifest_sha256": freeze["reserve_manifest_sha256"],
        "retrieval_failure_is_paywall_evidence": False,
        "read_status": "not_read",
        "interpretation": (
            "Only the prospectively frozen reserve prefix was attempted. "
            "Retrieval stopped immediately after the verified-PDF target was "
            "reached; exhausted retrieval remains distinct from paywall or "
            "full-text absence."
        ),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["target_reached"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
