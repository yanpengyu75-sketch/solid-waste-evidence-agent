from __future__ import annotations

import csv
from pathlib import Path

from solid_waste_lci_agent.screening_validation import (
    HUMAN_REFERENCE_FIELDS,
    build_human_reference_rows,
)


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v1"
MANIFEST = DISCOVERY / "screening_validation_manifest.csv"
OUTPUT = DISCOVERY / "screening_human_reference_template.csv"


def main() -> int:
    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    reference_rows = build_human_reference_rows(rows)
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=HUMAN_REFERENCE_FIELDS)
        writer.writeheader()
        writer.writerows(reference_rows)
    print(OUTPUT)
    print(f"rows: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
