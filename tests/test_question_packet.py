from __future__ import annotations

from solid_waste_lci_agent.question_packet import (
    RawQuestionPacket,
    _raw_packet_issues,
)
from solid_waste_lci_agent.generic_schema import (
    DocumentArtifact,
    DocumentPage,
)


def _document() -> DocumentArtifact:
    quote = (
        "The recovered product reached a lithium recovery of 92.5% on a "
        "dry-feed basis."
    )
    return DocumentArtifact(
        document_id="doc_test",
        source_path="test.pdf",
        source_name="test.pdf",
        media_type="application/pdf",
        sha256="a" * 64,
        pages=[
            DocumentPage(
                page_number=2,
                text=quote,
                char_count=len(quote),
                has_extractable_text=True,
                table_markers=[],
                figure_markers=[],
            )
        ],
        char_count=len(quote),
        scanned_pdf_suspected=False,
    )


def test_valid_question_packet_candidate_is_verified() -> None:
    raw = RawQuestionPacket(
        status="candidate",
        scientific_question=(
            "What lithium recovery was reported for the recovered product "
            "on a dry-feed basis?"
        ),
        outcome_kind="scalar",
        outcome_values=[92.5],
        outcome_unit_or_type="%",
        outcome_basis="lithium recovery",
        evidence_page=2,
        evidence_locator="Results",
        evidence_quote=(
            "The recovered product reached a lithium recovery of 92.5% on a "
            "dry-feed basis."
        ),
        required_keywords=["recovered product", "lithium recovery"],
        selection_reason="central reported recovery result",
        abstention_reason=None,
    )
    issues, evidence = _raw_packet_issues(raw, _document())
    assert issues == []
    assert evidence is not None and evidence.verified is True


def test_numeric_answer_leak_and_missing_keyword_are_rejected() -> None:
    raw = RawQuestionPacket(
        status="candidate",
        scientific_question="Was lithium recovery 92.5%?",
        outcome_kind="scalar",
        outcome_values=[92.5],
        outcome_unit_or_type="%",
        outcome_basis="lithium recovery",
        evidence_page=2,
        evidence_locator="Results",
        evidence_quote=(
            "The recovered product reached a lithium recovery of 92.5% on a "
            "dry-feed basis."
        ),
        required_keywords=["recovered product", "not in quote"],
        selection_reason="test",
        abstention_reason=None,
    )
    issues, _ = _raw_packet_issues(raw, _document())
    assert "numeric_answer_leaked_into_question" in issues
    assert "keyword_not_in_quote:not in quote" in issues
    assert "keyword_not_in_question:not in quote" in issues
