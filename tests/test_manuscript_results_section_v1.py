from __future__ import annotations

from pathlib import Path

from scripts.build_manuscript_results_section_v1 import (
    CLAIM_MAP,
    FIGURE_DIR,
    ROOT,
    SECTIONS,
)


def test_results_section_uses_existing_figures_and_no_placeholders() -> None:
    full_text = "\n".join(
        part
        for section in SECTIONS
        for part in [section["heading"], *section["paragraphs"], section["caption"]]
    )
    assert "[RESULT" not in full_text
    assert "[VALUE" not in full_text
    assert "machine-provisional anchors" in full_text
    assert "not an independent human Gold standard" in full_text

    for section in SECTIONS:
        assert (FIGURE_DIR / section["figure"]).is_file()
        assert 0 < section["figure_width"] <= 6.5


def test_claim_map_has_auditable_sources_and_bounded_extensions() -> None:
    allowed_statuses = {
        "descriptive_supported",
        "formal_null_result",
        "exploratory_descriptive",
        "automatic_diagnostic",
    }
    assert len(CLAIM_MAP) == 8
    assert {row["claim_id"] for row in CLAIM_MAP} == {
        "R1",
        "R2",
        "R3",
        "R4",
        "R5",
        "R6",
        "R7",
        "R8",
    }

    for row in CLAIM_MAP:
        assert row["status"] in allowed_statuses
        assert row["prohibited_extension"]
        for source in row["evidence"].split("; "):
            assert (ROOT / Path(source)).is_file(), source


def test_results_section_does_not_claim_unvalidated_downstream_success() -> None:
    full_text = " ".join(
        paragraph
        for section in SECTIONS
        for paragraph in section["paragraphs"]
    )
    assert "did not yet convert the extracted claims" in full_text
    assert "did not establish which method made the correct engineering decision" in full_text
    assert "did not support a superiority claim" in full_text
