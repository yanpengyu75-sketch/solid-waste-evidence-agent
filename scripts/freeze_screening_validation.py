from __future__ import annotations

import csv
from pathlib import Path

from solid_waste_lci_agent.screening_validation import (
    select_screening_validation_rows,
)


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v1"
RECOVERY = DISCOVERY / "open_pdf_recovery_manifest.csv"
METADATA = DISCOVERY / "candidate_metadata.csv"
DEVELOPMENT = DISCOVERY / "screening_development_manifest.csv"
OUTPUT = DISCOVERY / "screening_validation_manifest.csv"
TARGET = 20
SEED = 20260714
SCREENING_CODE_COMMIT = "3ad1f15"


def main() -> int:
    recovery = list(csv.DictReader(RECOVERY.open(encoding="utf-8-sig")))
    metadata = {
        row["paper_id"]: row
        for row in csv.DictReader(METADATA.open(encoding="utf-8-sig"))
    }
    development_ids = {
        row["paper_id"]
        for row in csv.DictReader(DEVELOPMENT.open(encoding="utf-8-sig"))
    }
    candidates = []
    for row in recovery:
        if (
            row["download_verification"] != "verified_pdf"
            or row["retrieval_method"] != "direct_pdf_url"
            or row["paper_id"] in development_ids
        ):
            continue
        meta = metadata.get(row["paper_id"], {})
        candidates.append(
            {
                "paper_id": row["paper_id"],
                "doi": row["doi"],
                "title": row["title"],
                "waste_class": meta.get("waste_class", "other"),
                "source_path": row["local_path"],
                "sha256": row["sha256"],
            }
        )
    selected = select_screening_validation_rows(
        candidates,
        target=TARGET,
        seed=SEED,
    )
    fieldnames = [
        "paper_id",
        "doi",
        "title",
        "waste_class",
        "source_path",
        "sha256",
        "frozen_before_screening",
        "screening_code_commit",
        "human_reference_status",
        "screening_output_path",
        "notes",
    ]
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for row in selected:
            writer.writerow(
                {
                    **row,
                    "frozen_before_screening": "true",
                    "screening_code_commit": SCREENING_CODE_COMMIT,
                    "human_reference_status": "not_annotated",
                    "screening_output_path": "",
                    "notes": (
                        "Selected from byte-verified PDFs by metadata only; "
                        "must not drive screening-rule changes"
                    ),
                }
            )
    print(f"frozen screening-validation papers: {len(selected)}")
    print(OUTPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
