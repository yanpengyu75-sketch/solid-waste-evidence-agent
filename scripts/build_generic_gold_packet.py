from __future__ import annotations

import csv
from pathlib import Path

from solid_waste_lci_agent.generic_gold import (
    GENERIC_GOLD_FIELDS,
    build_blinded_generic_gold_rows,
)


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/corpus/formal_generic_evaluation_candidate_manifest.csv"
OUTPUT = (
    ROOT
    / "data/corpus/gold/generic_extraction_v1"
    / "blinded_reference_template.csv"
)


def main() -> int:
    papers = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    rows = build_blinded_generic_gold_rows(papers)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=GENERIC_GOLD_FIELDS,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    print(OUTPUT)
    print(f"papers: {len(papers)}; blank field slots: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
