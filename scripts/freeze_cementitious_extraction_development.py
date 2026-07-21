from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v1"
RECOVERY = DISCOVERY / "open_pdf_recovery_manifest.csv"
SCREENING_DEVELOPMENT = DISCOVERY / "screening_development_manifest.csv"
SCREENING_VALIDATION = DISCOVERY / "screening_validation_manifest.csv"
OUTPUT = DISCOVERY / "cementitious_extraction_development_manifest.csv"


def _ids(path: Path) -> set[str]:
    return {
        row["paper_id"]
        for row in csv.DictReader(path.open(encoding="utf-8-sig"))
    }


def main() -> int:
    forbidden = _ids(SCREENING_DEVELOPMENT) | _ids(SCREENING_VALIDATION)
    rows = []
    for row in csv.DictReader(RECOVERY.open(encoding="utf-8-sig")):
        if (
            row["download_verification"] == "verified_pdf"
            and row["paper_id"] not in forbidden
        ):
            rows.append(
                {
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "title": row["title"],
                    "source_path": row["local_path"],
                    "sha256": row["sha256"],
                    "role": "cementitious_extraction_development",
                    "may_enter_gold": "false",
                    "may_enter_sealed_test": "false",
                    "may_count_as_rq1": "false",
                    "notes": (
                        "Pre-registered for downstream adapter development; "
                        "not screening validation, Gold, sealed or RQ1"
                    ),
                }
            )
    rows.sort(key=lambda row: row["paper_id"])
    fieldnames = list(rows[0]) if rows else [
        "paper_id",
        "doi",
        "title",
        "source_path",
        "sha256",
        "role",
        "may_enter_gold",
        "may_enter_sealed_test",
        "may_count_as_rq1",
        "notes",
    ]
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"cementitious extraction development papers: {len(rows)}")
    print(OUTPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
