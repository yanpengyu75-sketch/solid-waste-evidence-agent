from __future__ import annotations

from solid_waste_lci_agent.decision_anchor import (
    summarize_decision_anchor_candidates,
)
from solid_waste_lci_agent.generic_schema import (
    DocumentArtifact,
    DocumentPage,
)


def _document(*pages: str) -> DocumentArtifact:
    page_rows = [
        DocumentPage(
            page_number=index,
            text=text,
            char_count=len(text),
            has_extractable_text=bool(text),
            table_markers=[],
            figure_markers=[],
        )
        for index, text in enumerate(pages, start=1)
    ]
    return DocumentArtifact(
        document_id="doc_test",
        source_path="test.pdf",
        source_name="test.pdf",
        media_type="application/pdf",
        sha256="0" * 64,
        pages=page_rows,
        char_count=sum(len(page) for page in pages),
        scanned_pdf_suspected=False,
    )


def test_optimum_numeric_sentence_is_detected() -> None:
    document = _document(
        "The optimum temperature was 500 °C and produced the highest oil "
        "yield of 62.5% among the tested conditions."
    )
    result = summarize_decision_anchor_candidates(document)
    assert result["status"] == (
        "machine_provisional_decision_anchor_candidate"
    )
    assert result["top_anchor"]["decision_type"] == "optimum"
    assert result["top_anchor"]["score"] >= 12


def test_non_numeric_best_claim_is_not_an_anchor() -> None:
    document = _document(
        "The treated sample showed the best overall performance."
    )
    result = summarize_decision_anchor_candidates(document)
    assert result["status"] == "no_machine_decision_anchor_candidate"


def test_reference_pages_are_skipped() -> None:
    document = _document(
        "References. Smith et al. reported the optimum yield of 80%."
    )
    result = summarize_decision_anchor_candidates(document)
    assert result["candidate_span_count"] == 0
