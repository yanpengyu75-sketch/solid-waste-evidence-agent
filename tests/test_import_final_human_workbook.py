from __future__ import annotations

from scripts.import_final_human_workbook import _canonical_header


def test_bilingual_headers_map_back_to_canonical_fields() -> None:
    assert _canonical_header("纳入决定 (reference_decision)") == (
        "reference_decision"
    )
    assert _canonical_header("字段名 (field_name)") == "field_name"
