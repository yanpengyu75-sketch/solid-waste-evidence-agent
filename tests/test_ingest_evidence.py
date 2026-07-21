from __future__ import annotations

from solid_waste_lci_agent.ingest import (
    ingest_document,
    locate_quote,
    normalize_evidence_text,
    verify_quote,
)


def test_evidence_normalization_removes_pdf_soft_hyphen() -> None:
    source = "The difference in \u00adCO2 concentrations was 25 to 56%."
    quote = "The difference in CO2 concentrations was 25 to 56%."
    assert normalize_evidence_text(source) == normalize_evidence_text(
        quote
    )


def test_evidence_normalization_uses_compatibility_unicode() -> None:
    source = "N₂ flow was 30 l h−¹."
    quote = "N2 flow was 30 l h−1."
    assert normalize_evidence_text(source) == normalize_evidence_text(
        quote
    )


def test_quote_verification_allows_only_terminal_punctuation_boundary(
    tmp_path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "The yield reached 79% under the reported conditions "
        "(Figure 2).",
        encoding="utf-8",
    )
    verified, note = verify_quote(
        ingest_document(source),
        page=1,
        quote="The yield reached 79% under the reported conditions.",
    )
    assert verified is True
    assert note == (
        "normalized quote found after terminal punctuation removal"
    )


def test_quote_verification_does_not_allow_internal_paraphrase(
    tmp_path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nThe yield reached 79% under the reported conditions.",
        encoding="utf-8",
    )
    verified, _ = verify_quote(
        ingest_document(source),
        page=1,
        quote="The product yield was 79% under the reported conditions.",
    )
    assert verified is False


def test_quote_locator_recovers_one_wrong_declared_page(tmp_path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nIntroduction.\n"
        "[PAGE 2]\nThe product yield reached 79%.",
        encoding="utf-8",
    )
    verified, note, page = locate_quote(
        ingest_document(source),
        page=1,
        quote="The product yield reached 79%.",
    )
    assert verified is True
    assert page == 2
    assert note == (
        "exact normalized quote relocated from page 1 to page 2"
    )


def test_quote_locator_rejects_ambiguous_cross_page_match(tmp_path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nIntroduction.\n"
        "[PAGE 2]\nThe product yield reached 79%.\n"
        "[PAGE 3]\nThe product yield reached 79%.",
        encoding="utf-8",
    )
    verified, note, page = locate_quote(
        ingest_document(source),
        page=1,
        quote="The product yield reached 79%.",
    )
    assert verified is False
    assert page == 1
    assert "multiple other pages: 2, 3" in note
