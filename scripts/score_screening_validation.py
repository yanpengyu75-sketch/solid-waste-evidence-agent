from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from solid_waste_lci_agent.screening_validation import (
    score_screening_predictions,
)


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v1"
PREDICTIONS = (
    DISCOVERY
    / "screening_validation_outputs"
    / "screening_predictions.csv"
)
REFERENCES = DISCOVERY / "screening_human_reference_template.csv"
OUTPUT = (
    DISCOVERY
    / "screening_validation_outputs"
    / "screening_validation_metrics.json"
)


def main() -> int:
    prediction_rows = list(
        csv.DictReader(PREDICTIONS.open(encoding="utf-8-sig"))
    )
    reference_rows = list(
        csv.DictReader(REFERENCES.open(encoding="utf-8-sig"))
    )
    report = score_screening_predictions(prediction_rows, reference_rows)
    report["prediction_file_sha256"] = hashlib.sha256(
        PREDICTIONS.read_bytes()
    ).hexdigest()
    report["reference_file_sha256"] = hashlib.sha256(
        REFERENCES.read_bytes()
    ).hexdigest()
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
