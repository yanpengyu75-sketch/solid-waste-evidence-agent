from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.cementitious_dataset import (
    collect_cementitious_rows,
)


def test_collect_cementitious_rows_keeps_method_and_readiness(
    tmp_path: Path,
) -> None:
    run = tmp_path / "paper" / "full_agent"
    run.mkdir(parents=True)
    (run / "dataset_rows.json").write_text(
        json.dumps(
            [
                {
                    "paper_id": "p1",
                    "record_id": "m1",
                    "model_ready": True,
                }
            ]
        ),
        encoding="utf-8",
    )
    (run / "run_result.json").write_text(
        json.dumps(
            {
                "run_id": "r1",
                "method": "full_agent",
                "status": "completed",
                "document_id": "d1",
                "model_mode": "fake",
                "model_id": "fake",
                "extraction_path": "extraction.json",
                "dataset_rows_path": "dataset_rows.json",
                "extracted_record_count": 1,
                "compiled_row_count": 1,
                "model_ready_row_count": 1,
                "review_items": [],
                "abstention_reason": None,
                "audit_log": [],
            }
        ),
        encoding="utf-8",
    )
    rows, audit = collect_cementitious_rows(
        tmp_path,
        method="full_agent",
    )
    assert rows[0]["method"] == "full_agent"
    assert audit["rows"] == 1
    assert audit["model_ready_rows"] == 1
