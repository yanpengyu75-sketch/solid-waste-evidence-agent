from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

from solid_waste_lci_agent.decision_human_reference import (
    HEADERS,
    human_reference_payload,
    load_human_reference_rows,
    validate_human_reference_row,
)


def _workbook(path: Path, *, status: str = "已完成") -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "人工Reference"
    sheet.append(HEADERS)
    sheet.append(
        [
            1,
            "paper_01",
            "10.test/1",
            "Test paper",
            "leaching",
            "/tmp/paper.pdf",
            "Which route was preferred?",
            "top1_choice",
            "有效",
            "Route A",
            "",
            "",
            "",
            2,
            "Results",
            "Route A produced the highest recovery.",
            "是",
            "否",
            "高",
            status,
            "",
        ]
    )
    workbook.save(path)


def test_completed_human_reference_row_is_valid(
    tmp_path: Path,
) -> None:
    path = tmp_path / "reference.xlsx"
    _workbook(path)
    rows = load_human_reference_rows(path)
    assert len(rows) == 1
    assert validate_human_reference_row(rows[0]) == []
    payload = human_reference_payload(rows[0])
    assert payload["reference_choice"] == "Route A"
    assert payload["reference_class"] == (
        "single_expert_blinded_reference"
    )


def test_incomplete_human_reference_blocks_freeze(
    tmp_path: Path,
) -> None:
    path = tmp_path / "reference.xlsx"
    _workbook(path, status="进行中")
    row = load_human_reference_rows(path)[0]
    assert any(
        issue.endswith("annotation_not_completed")
        for issue in validate_human_reference_row(row)
    )
