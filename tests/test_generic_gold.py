from __future__ import annotations

import csv
from pathlib import Path

from solid_waste_lci_agent.generic_gold import (
    build_blinded_generic_gold_rows,
    validate_blinded_generic_gold_rows,
)


ROOT = Path(__file__).resolve().parents[1]


def test_generic_gold_packet_is_blinded_and_blank() -> None:
    papers = list(
        csv.DictReader(
            (
                ROOT
                / "data/corpus/formal_generic_evaluation_candidate_manifest.csv"
            ).open(encoding="utf-8-sig")
        )
    )
    rows = build_blinded_generic_gold_rows(papers, slots_per_paper=3)
    assert len(rows) == 18
    assert not validate_blinded_generic_gold_rows(rows)
    assert all(not row["value"] for row in rows)
    assert all(not row["evidence_quote"] for row in rows)
    assert all("prediction" not in key for key in rows[0])


def test_reported_gold_row_requires_source_evidence() -> None:
    rows = build_blinded_generic_gold_rows(
        [
            {
                "paper_id": "p1",
                "doi": "10.1/p1",
                "title": "Paper",
                "process_family": "thermal",
                "source_path": "paper.pdf",
            }
        ],
        slots_per_paper=1,
    )
    rows[0]["field_status"] = "reported"
    assert validate_blinded_generic_gold_rows(rows)
