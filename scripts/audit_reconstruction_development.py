from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCE_MANIFEST = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_source_data_manifest.csv"
)
RESULT_DIR = (
    ROOT
    / "results/evidence_readiness_v3/reconstruction_development"
)
OUTPUT = RESULT_DIR / "development_audit.json"


def build_audit() -> dict[str, Any]:
    with SOURCE_MANIFEST.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        sources = list(csv.DictReader(stream))
    results = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(RESULT_DIR.glob("*.json"))
        if path.name != OUTPUT.name
    ]
    completed = [
        result for result in results if result.get("status") == "completed"
    ]
    kinds = [
        result["reconstructed_outcome"]["kind"]
        for result in completed
        if result.get("reconstructed_outcome")
    ]
    errors: list[str] = []
    if not all(
        result.get("source_hash_verified") is True
        for result in completed
    ):
        errors.append("completed_reconstruction_without_verified_hash")
    if not all(
        result.get("review_items") == [] for result in completed
    ):
        errors.append("completed_reconstruction_has_review_items")
    return {
        "audit_id": "reported_reconstruction_development_audit_v1",
        "generated_at": "2026-07-16",
        "role": "retrieval_pilot_development",
        "verified_source_data_files": sum(
            row["status"] == "verified_source_data_file"
            for row in sources
        ),
        "papers_with_verified_source_data": len(
            {
                row["paper_id"]
                for row in sources
                if row["status"] == "verified_source_data_file"
            }
        ),
        "reconstruction_runs": len(results),
        "completed_reconstructions": len(completed),
        "reconstructed_outcome_kinds": kinds,
        "all_completed_sources_hash_verified": not errors,
        "used_for_tuning": True,
        "eligible_for_formal_evaluation": False,
        "formal_reconstruction_completed": False,
        "error_count": len(errors),
        "errors": errors,
        "interpretation": (
            "The curve and optimum were recalculated from a publisher XLSX "
            "and demonstrate that the generic reconstruction engine can use "
            "real source data. The paper and outputs are development evidence "
            "and cannot be reported as formal unseen performance."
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
