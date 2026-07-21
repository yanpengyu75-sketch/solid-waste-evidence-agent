from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.fulltext_screening import screen_fulltext


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v1"
MANIFEST = DISCOVERY / "screening_validation_manifest.csv"
OUTPUT = DISCOVERY / "screening_validation_outputs"


def main() -> int:
    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    results = []
    for row in rows:
        screen = screen_fulltext(
            ROOT / row["source_path"],
            metadata=row,
        )
        output_path = OUTPUT / (
            row["paper_id"].replace("/", "_").replace("(", "").replace(")", "")
            + ".json"
        )
        output_path.write_text(
            json.dumps(
                {
                    **{
                        key: value
                        for key, value in screen.__dict__.items()
                        if key != "evidence"
                    },
                    "evidence": [
                        item.__dict__ for item in screen.evidence
                    ],
                    "screening_code_commit": row["screening_code_commit"],
                    "human_reference_status": row["human_reference_status"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        results.append(
            {
                "paper_id": row["paper_id"],
                "screening_decision": screen.screening_decision,
                "extraction_readiness": screen.extraction_readiness,
                "screening_output_path": str(output_path.relative_to(ROOT)),
                "human_reference_status": row["human_reference_status"],
            }
        )
    with (OUTPUT / "screening_predictions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    audit = {
        "papers": len(results),
        "prediction_counts": dict(
            sorted(Counter(row["screening_decision"] for row in results).items())
        ),
        "human_reference_available": False,
        "confusion_matrix_status": "deferred_optional_no_claim",
        "rule_changes_after_scoring_prohibited": True,
    }
    (OUTPUT / "screening_validation_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
