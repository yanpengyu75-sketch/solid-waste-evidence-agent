from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]
QUEUE = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_queue.csv"
)
MANIFEST = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_download_manifest.csv"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "retrieval_pilot_parse_audit.json"
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _wilson_interval(
    successes: int,
    trials: int,
    *,
    z: float = 1.959963984540054,
) -> tuple[float, float] | None:
    if trials <= 0:
        return None
    proportion = successes / trials
    denominator = 1 + z**2 / trials
    center = (
        proportion + z**2 / (2 * trials)
    ) / denominator
    half_width = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / trials
            + z**2 / (4 * trials**2)
        )
        / denominator
    )
    return max(0.0, center - half_width), min(
        1.0,
        center + half_width,
    )


def build_audit(
    *,
    queue_path: Path = QUEUE,
    manifest_path: Path = MANIFEST,
) -> dict[str, Any]:
    with queue_path.open(encoding="utf-8-sig", newline="") as stream:
        queue = list(csv.DictReader(stream))
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        manifest = list(csv.DictReader(stream))
    queue_by_id = {row["paper_id"]: row for row in queue}
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in manifest:
        paper_id = item["paper_id"]
        queue_row = queue_by_id.get(paper_id)
        if queue_row is None:
            errors.append(f"manifest_item_not_in_queue:{paper_id}")
            continue
        verified = item["download_verification"] == "verified_pdf"
        parse_status = "not_attempted"
        page_count = 0
        character_count = 0
        file_checks_pass = False
        local_path = item["local_path"]
        if verified:
            source = ROOT / local_path
            if not source.exists():
                errors.append(f"verified_file_missing:{paper_id}")
                parse_status = "failed"
            else:
                prefix_valid = source.read_bytes()[:4] == b"%PDF"
                size_valid = source.stat().st_size > 10_000
                hash_valid = _sha(source) == item["sha256"]
                file_checks_pass = (
                    prefix_valid and size_valid and hash_valid
                )
                if not file_checks_pass:
                    errors.append(f"verified_file_check_failed:{paper_id}")
                    parse_status = "failed"
                else:
                    try:
                        document = ingest_document(source)
                        page_count = len(document.pages)
                        character_count = len(document.source_text)
                        parse_status = (
                            "parsed"
                            if page_count > 0 and character_count > 1000
                            else "insufficient_text"
                        )
                        if parse_status != "parsed":
                            errors.append(
                                f"insufficient_extracted_text:{paper_id}"
                            )
                    except Exception as exc:
                        parse_status = "failed"
                        errors.append(
                            f"parse_failed:{paper_id}:{type(exc).__name__}"
                        )
        else:
            if local_path:
                errors.append(
                    f"unverified_item_has_local_path:{paper_id}"
                )
            parse_status = "not_available"
        rows.append(
            {
                "paper_id": paper_id,
                "doi": item["doi"],
                "process_family": queue_row["process_family"],
                "download_verification": item[
                    "download_verification"
                ],
                "retrieval_method": item["retrieval_method"],
                "file_checks_pass": file_checks_pass,
                "parse_status": parse_status,
                "page_count": page_count,
                "character_count": character_count,
                "access_classification": item[
                    "access_classification"
                ],
                "read_status": item["read_status"],
            }
        )
    verified_rows = [
        row
        for row in rows
        if row["download_verification"] == "verified_pdf"
    ]
    parsed_rows = [
        row for row in verified_rows if row["parse_status"] == "parsed"
    ]
    family_attempts = Counter(row["process_family"] for row in rows)
    family_verified = Counter(
        row["process_family"] for row in verified_rows
    )
    yield_interval = _wilson_interval(len(verified_rows), len(rows))
    family_yield = {
        family: {
            "attempted": family_attempts[family],
            "verified_pdf": family_verified[family],
            "verified_fraction": (
                family_verified[family] / family_attempts[family]
            ),
        }
        for family in sorted(family_attempts)
    }
    return {
        "audit_id": "evidence_readiness_retrieval_pilot_parse_audit_v1",
        "generated_at": "2026-07-16",
        "role": "retrieval_pilot_development",
        "attempted": len(rows),
        "verified_pdf": len(verified_rows),
        "parsed_verified_pdf": len(parsed_rows),
        "retrieval_exhausted": sum(
            row["download_verification"] == "retrieval_exhausted"
            for row in rows
        ),
        "verified_fraction": (
            len(verified_rows) / len(rows) if rows else None
        ),
        "verified_fraction_wilson_95ci": (
            list(yield_interval) if yield_interval else None
        ),
        "family_retrieval_yield": family_yield,
        "all_verified_files_pass_byte_size_hash_checks": all(
            row["file_checks_pass"] for row in verified_rows
        ),
        "all_verified_pdfs_parsed": len(parsed_rows)
        == len(verified_rows),
        "all_items_not_read": all(
            row["read_status"] == "not_read" for row in rows
        ),
        "retrieval_failure_is_paywall_evidence": False,
        "formal_inclusion_completed": False,
        "eligible_for_formal_evaluation": False,
        "error_count": len(errors),
        "errors": errors,
        "papers": rows,
        "interpretation": (
            "The pilot estimates automated retrieval and text-parsing yield. "
            "retrieval_exhausted remains distinct from paid, unavailable or "
            "nonexistent full text, and no paper receives a formal inclusion "
            "decision. The interval is a pilot uncertainty estimate and is "
            "not a frozen formal sample-size justification."
        ),
    }


def main() -> int:
    audit = build_audit()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["error_count"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
