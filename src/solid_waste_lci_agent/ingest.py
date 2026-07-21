from __future__ import annotations

import hashlib
import mimetypes
import re
import unicodedata
from pathlib import Path

from .generic_schema import DocumentArtifact, DocumentPage


PAGE_MARKER = re.compile(r"(?m)^\[PAGE\s+(\d+)\]\s*$")
TABLE_MARKER = re.compile(
    r"\b(?:table|tab\.)\s*(?:s?\d+[a-z]?|[ivx]+)\b",
    flags=re.IGNORECASE,
)
FIGURE_MARKER = re.compile(
    r"\b(?:figure|fig\.)\s*(?:s?\d+[a-z]?|[ivx]+)\b",
    flags=re.IGNORECASE,
)


def _page_model(page_number: int, text: str) -> DocumentPage:
    clean = text.strip()
    return DocumentPage(
        page_number=page_number,
        text=clean,
        char_count=len(clean),
        has_extractable_text=bool(clean),
        table_markers=sorted(set(TABLE_MARKER.findall(clean))),
        figure_markers=sorted(set(FIGURE_MARKER.findall(clean))),
    )


def _split_marked_text(text: str) -> list[DocumentPage]:
    matches = list(PAGE_MARKER.finditer(text))
    if not matches:
        return [_page_model(1, text)]
    pages: list[DocumentPage] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )
        pages.append(
            _page_model(int(match.group(1)), text[start:end])
        )
    return pages


def ingest_document(path: str | Path) -> DocumentArtifact:
    source = Path(path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(source)
    raw = source.read_bytes()
    suffix = source.suffix.lower()
    if suffix == ".pdf":
        import fitz

        document = fitz.open(source)
        pages = [
            _page_model(index, page.get_text())
            for index, page in enumerate(document, start=1)
        ]
        media_type = "application/pdf"
    elif suffix in {".txt", ".md", ".text"}:
        text = raw.decode("utf-8", errors="replace")
        pages = _split_marked_text(text)
        media_type = "text/plain"
    else:
        guessed = mimetypes.guess_type(source.name)[0]
        raise ValueError(
            f"Unsupported input type {guessed or suffix!r}; "
            "only PDF and UTF-8 text are accepted"
        )
    char_count = sum(page.char_count for page in pages)
    nonempty_pages = sum(page.has_extractable_text for page in pages)
    scanned = (
        media_type == "application/pdf"
        and (
            nonempty_pages == 0
            or char_count / max(len(pages), 1) < 80
        )
    )
    digest = hashlib.sha256(raw).hexdigest()
    return DocumentArtifact(
        document_id=f"doc_{digest[:16]}",
        source_path=str(source),
        source_name=source.name,
        media_type=media_type,
        sha256=digest,
        pages=pages,
        char_count=char_count,
        scanned_pdf_suspected=scanned,
    )


def extract_pdf_text(pdf_path: str | Path) -> str:
    """Extract text while retaining page markers for evidence auditing."""
    artifact = ingest_document(pdf_path)
    if artifact.media_type != "application/pdf":
        raise ValueError(f"Expected PDF, got {artifact.media_type}")
    return artifact.source_text


def save_pdf_text(pdf_path: str | Path, output_path: str | Path) -> Path:
    output = Path(output_path)
    output.write_text(extract_pdf_text(pdf_path), encoding="utf-8")
    return output


def normalize_evidence_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00ad", "")
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)
    text = re.sub(r"(?<=\w)-(?=\w)", "", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def verify_quote(
    document: DocumentArtifact,
    *,
    page: int | None,
    quote: str,
) -> tuple[bool, str]:
    verified, note, _ = locate_quote(
        document,
        page=page,
        quote=quote,
    )
    return verified, note


def locate_quote(
    document: DocumentArtifact,
    *,
    page: int | None,
    quote: str,
) -> tuple[bool, str, int | None]:
    """Verify a verbatim quote and deterministically recover its source page.

    The declared page is checked first. If it is wrong but the same normalized
    quote occurs on exactly one other page, that page is returned with an
    explicit relocation note. Multiple cross-page matches remain unresolved.
    """

    normalized_quote = normalize_evidence_text(quote)
    if len(normalized_quote) < 3:
        return False, "quote is empty or too short", page

    def page_match(candidate: DocumentPage) -> str | None:
        normalized_page = normalize_evidence_text(candidate.text)
        if normalized_quote in normalized_page:
            return "exact"
        boundary_quote = normalized_quote.rstrip(".;,:")
        if (
            boundary_quote != normalized_quote
            and len(boundary_quote) >= 3
            and boundary_quote in normalized_page
        ):
            return "terminal_punctuation"
        quote_lines = [
            normalize_evidence_text(line)
            for line in quote.splitlines()
            if normalize_evidence_text(line)
        ]
        if (
            len(quote_lines) > 1
            and all(line in normalized_page for line in quote_lines)
        ):
            return "exact_lines"
        return None

    declared_pages = (
        [item for item in document.pages if item.page_number == page]
        if page is not None
        else document.pages
    )
    for candidate in declared_pages:
        match_type = page_match(candidate)
        if match_type == "exact":
            return (
                True,
                "exact normalized quote found on declared page",
                candidate.page_number,
            )
        if match_type == "terminal_punctuation":
            return (
                True,
                "normalized quote found after terminal punctuation removal",
                candidate.page_number,
            )
        if match_type == "exact_lines":
            return (
                True,
                "all exact normalized quote lines found on declared page",
                candidate.page_number,
            )

    if page is None:
        return False, "quote was not found in the document", None

    matches = [
        (candidate.page_number, page_match(candidate))
        for candidate in document.pages
        if candidate.page_number != page
    ]
    matches = [
        (page_number, match_type)
        for page_number, match_type in matches
        if match_type is not None
    ]
    if len(matches) == 1:
        matched_page, match_type = matches[0]
        match_label = {
            "exact": "exact normalized quote",
            "terminal_punctuation": (
                "normalized quote after terminal punctuation removal"
            ),
            "exact_lines": "all exact normalized quote lines",
        }[match_type]
        return (
            True,
            f"{match_label} relocated from page {page} to page {matched_page}",
            matched_page,
        )
    if len(matches) > 1:
        matched_pages = ", ".join(str(item[0]) for item in matches)
        return (
            False,
            "quote was not found on the declared page and occurs on "
            f"multiple other pages: {matched_pages}",
            page,
        )
    if not declared_pages:
        return False, f"page {page} is outside the document", page
    return False, "quote was not found on the declared page", page
