from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]
FORMAL = ROOT / "data/corpus/evidence_readiness_v3/formal_manifest.csv"
RESERVE = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_retrieval_reserve.csv"
)
PRIMARY_DOWNLOAD = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_download_manifest.csv"
)
TOPUP = ROOT / "data/corpus/evidence_readiness_v3/formal_topup_manifest.csv"
FREEZE = ROOT / "results/evidence_readiness_v3/formal_freeze_audit.json"
OUTPUT = ROOT / "results/evidence_readiness_v3/formal_retrieval_audit.json"
VERIFIED_MANIFEST = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_verified_manifest.csv"
)


VERIFIED_FIELDS = [
    "paper_id",
    "doi",
    "title",
    "process_family",
    "selection_phase",
    "selection_rank",
    "local_path",
    "bytes",
    "sha256",
    "page_count",
    "character_count",
    "parse_status",
    "used_for_tuning",
    "formal_eligibility_status",
    "read_status",
]


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_audit() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    freeze = json.loads(FREEZE.read_text(encoding="utf-8"))
    formal = _rows(FORMAL)
    reserve = _rows(RESERVE)
    primary = _rows(PRIMARY_DOWNLOAD)
    topup = _rows(TOPUP)
    errors: list[str] = []
    if _sha(FORMAL) != freeze["formal_manifest_sha256"]:
        errors.append("formal_manifest_hash_mismatch")
    if _sha(RESERVE) != freeze["reserve_manifest_sha256"]:
        errors.append("reserve_manifest_hash_mismatch")
    if [row["paper_id"] for row in primary] != [
        row["paper_id"] for row in formal
    ]:
        errors.append("primary_download_does_not_match_frozen_manifest")
    if [row["paper_id"] for row in topup] != [
        row["paper_id"] for row in reserve[: len(topup)]
    ]:
        errors.append("topup_is_not_frozen_reserve_prefix")

    metadata = {
        row["paper_id"]: row
        for row in [*formal, *reserve[: len(topup)]]
    }
    downloads = [*primary, *topup]
    if len({row["paper_id"] for row in downloads}) != len(downloads):
        errors.append("duplicate_attempted_paper_id")
    verified_rows: list[dict[str, Any]] = []
    parse_failures: list[dict[str, str]] = []
    attempt_family = Counter()
    verified_family = Counter()
    for item in downloads:
        paper_id = item["paper_id"]
        meta = metadata.get(paper_id)
        if meta is None:
            errors.append(f"attempt_not_in_frozen_frame:{paper_id}")
            continue
        attempt_family[meta["process_family"]] += 1
        if item["download_verification"] != "verified_pdf":
            if item["local_path"]:
                errors.append(f"unverified_item_has_local_path:{paper_id}")
            continue
        source = ROOT / item["local_path"]
        if not source.exists():
            errors.append(f"verified_file_missing:{paper_id}")
            continue
        prefix_valid = source.read_bytes()[:4] == b"%PDF"
        size_valid = source.stat().st_size > 10_000
        hash_valid = _sha(source) == item["sha256"]
        if not (prefix_valid and size_valid and hash_valid):
            errors.append(f"verified_file_check_failed:{paper_id}")
            continue
        try:
            document = ingest_document(source)
            page_count = len(document.pages)
            character_count = len(document.source_text)
            parse_status = (
                "parsed"
                if page_count > 0 and character_count > 1000
                else "insufficient_text"
            )
        except Exception as exc:
            page_count = 0
            character_count = 0
            parse_status = "failed"
            errors.append(f"parse_failed:{paper_id}:{type(exc).__name__}")
        if parse_status != "parsed":
            parse_failures.append(
                {
                    "paper_id": paper_id,
                    "parse_status": parse_status,
                }
            )
            continue
        verified_family[meta["process_family"]] += 1
        verified_rows.append(
            {
                "paper_id": paper_id,
                "doi": item["doi"],
                "title": item["title"],
                "process_family": meta["process_family"],
                "selection_phase": meta["selection_phase"],
                "selection_rank": int(meta["selection_rank"]),
                "local_path": item["local_path"],
                "bytes": int(item["bytes"]),
                "sha256": item["sha256"],
                "page_count": page_count,
                "character_count": character_count,
                "parse_status": parse_status,
                "used_for_tuning": False,
                "formal_eligibility_status": (
                    "verified_pdf_and_parsed_pending_anchor_precheck"
                ),
                "read_status": "not_read",
            }
        )
    target = int(freeze["verified_fulltext_target"])
    family_yield = {
        family: {
            "attempted": attempt_family[family],
            "verified_and_parsed": verified_family[family],
            "verified_and_parsed_fraction": (
                verified_family[family] / attempt_family[family]
                if attempt_family[family]
                else None
            ),
        }
        for family in sorted(attempt_family)
    }
    report = {
        "audit_id": "evidence_readiness_formal_retrieval_v1",
        "generated_at": "2026-07-16",
        "formal_manifest_rows": len(formal),
        "reserve_rows_frozen": len(reserve),
        "primary_attempted": len(primary),
        "reserve_attempted": len(topup),
        "total_attempted": len(downloads),
        "verified_pdf": sum(
            row["download_verification"] == "verified_pdf"
            for row in downloads
        ),
        "verified_and_parsed": len(verified_rows),
        "verified_fulltext_target": target,
        "target_reached": len(verified_rows) >= target,
        "parse_failure_count": len(parse_failures),
        "parse_failures": parse_failures,
        "family_retrieval_yield": family_yield,
        "formal_manifest_hash_unchanged": (
            _sha(FORMAL) == freeze["formal_manifest_sha256"]
        ),
        "reserve_manifest_hash_unchanged": (
            _sha(RESERVE) == freeze["reserve_manifest_sha256"]
        ),
        "topup_is_frozen_reserve_prefix": [
            row["paper_id"] for row in topup
        ]
        == [row["paper_id"] for row in reserve[: len(topup)]],
        "all_verified_files_pass_byte_size_hash_checks": not any(
            value.startswith("verified_file_") for value in errors
        ),
        "all_verified_pdfs_parsed": not parse_failures,
        "all_items_not_read": all(
            row["read_status"] == "not_read" for row in downloads
        ),
        "used_for_tuning": False,
        "formal_inclusion_completed": False,
        "eligible_for_agent_execution": (
            len(verified_rows) >= target and not errors
        ),
        "error_count": len(errors),
        "errors": errors,
        "claim_boundary": (
            "This audit establishes a sealed, byte-verified and parseable "
            "cross-process full-text frame. It does not establish content "
            "eligibility, Agent accuracy, reconstruction success or decision "
            "validity."
        ),
    }
    return report, verified_rows


def main() -> int:
    report, verified = build_audit()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    VERIFIED_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with VERIFIED_MANIFEST.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=VERIFIED_FIELDS)
        writer.writeheader()
        writer.writerows(verified)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["eligible_for_agent_execution"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
