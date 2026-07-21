from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from .generic_schema import DocumentArtifact
from .ingest import ingest_document


FIELD_PATTERNS: dict[str, tuple[str, ...]] = {
    "solid_waste_input": (
        r"\b(?:waste|slag|fly ash|bottom ash|red mud|tailings|gangue|"
        r"phosphogypsum|rice husk ash|sewage sludge ash|recycled aggregate)\b",
    ),
    "cementitious_matrix": (
        r"\b(?:concrete|mortar|paste|cementitious|binder|geopolymer|"
        r"alkali[- ]activated|supersulfated cement)\b",
    ),
    "mixture_composition": (
        r"\b(?:mix|mixture) (?:design|proportion|composition)s?\b",
        r"\bproportions? of the (?:mix|mixture)s?\b",
        r"\b(?:mix|mixture) ratios?\b",
        r"\bmaterials? consumption per m\s*[³3]\b",
        r"\b(?:component|composition) ratio is usually\b",
        r"\brecipes? for the mixtures?\b",
        r"\b(?:kg/m3|kg/m³|wt%|mass ratio|mix ratio)\b",
    ),
    "waste_replacement_level": (
        r"\b(?:replacement|substitution) (?:ratio|level|percentage)\b",
        r"\blevels? of .{0,80}\bpartial replacement\b",
        r"\b\d+(?:\.\d+)?\s*(?:wt\s*)?%\s+(?:replacement|of (?:red mud|"
        r"slag|ash|tailings|gangue|phosphogypsum))\b",
    ),
    "water_or_activator": (
        r"\bwater\s*[-/]\s*(?:cement|binder|solid)s? ratio\b",
        r"\bw/[cb]\b",
        r"\b(?:alkali|alkaline) activator\b",
        r"\bsodium (?:silicate|hydroxide)\b",
    ),
    "curing_age": (
        r"\bcured? (?:for|until|at)\b",
        r"\bcured?.{0,100}\b(?:for|until|at)\b",
        r"\b(?:preserved|maintained|stored).{0,100}\b28\s*days?\b",
        r"\bcuring (?:age|time|period)s?\b",
        r"\b(?:1|3|7|14|28|56|90)(?:st|nd|rd|th)?[- ](?:day|d)\b",
        r"\bages? of .{0,50}\b28\b.{0,30}\bdays?\b",
    ),
    "curing_temperature": (
        r"\bcur(?:ed|ing).{0,80}\b\d+(?:\.\d+)?\s*°?\s*c\b",
        r"\b(?:ambient|room) temperature\b",
    ),
    "compressive_strength": (
        r"\b(?:cube |uniaxial |unconfined )?compressive strength\b",
    ),
    "compressive_strength_28d": (
        r"\b28[- ](?:day|d).{0,280}\bcompressive strength\b",
        r"\bcompressive strength.{0,280}\b28[- ](?:day|d)\b",
        r"\b28\s*d.{0,280}\bcompressive strength\b",
        r"\bcompressive strength at ages? of .{0,80}\b28\b",
        r"\bcompressive strength.{0,180}\b28\b.{0,40}\bdays?\b",
    ),
    "specimen_geometry": (
        r"\b\d+\s*[x×]\s*\d+(?:\s*[x×]\s*\d+)?\s*mm\b",
        r"\b(?:cube|cylinder|prism|beam) specimens?\b",
    ),
    "test_standard": (
        r"\b(?:ASTM|BS EN|EN |IS |GB/T|JIS|ISO)\s*[A-Z0-9/-]+\b",
    ),
}

EXCLUSION_PATTERNS: dict[str, tuple[str, ...]] = {
    "review_or_meta_analysis": (
        r"\breview\b",
        r"\bmeta-analysis\b",
        r"\bbibliometric\b",
    ),
    "secondary_prediction_only": (
        r"\bmachine learning\b",
        r"\bensemble learning regression\b",
        r"\bprediction model\b",
        r"\bestimating (?:the )?(?:unconfined )?compressive strength\b",
    ),
    "geotechnical_or_structural_out_of_scope": (
        r"\bsoil stabili[sz]ation\b",
        r"\blime stabili[sz]ation of bentonite\b",
        r"\bbentonite\b",
        r"\bcemented (?:paste )?backfill\b",
        r"\broadbase\b",
        r"\bsubgrade\b",
        r"\bdynamic mechanical properties\b",
    ),
}


@dataclass(frozen=True)
class FieldEvidence:
    field: str
    status: str
    page: int | None
    locator: str
    quote: str


@dataclass(frozen=True)
class FulltextScreen:
    paper_id: str
    doi: str
    title: str
    source_path: str
    sha256: str
    page_count: int
    char_count: int
    screening_decision: str
    exclusion_reason: str
    core_field_coverage: int
    core_field_total: int
    extraction_readiness: str
    evidence: tuple[FieldEvidence, ...]


def _quote_window(text: str, start: int, end: int, *, width: int = 220) -> str:
    left = max(0, start - width // 2)
    right = min(len(text), end + width)
    quote = re.sub(r"\s+", " ", text[left:right]).strip()
    return quote


def _searchable_text(text: str) -> str:
    dehyphenated = re.sub(r"(?<=\w)-\s+(?=\w)", "", text)
    return re.sub(r"\s+", " ", dehyphenated)


def _locator(text: str, start: int) -> str:
    prefix = text[max(0, start - 400) : start]
    matches = list(
        re.finditer(
            r"\b(?:Table|Fig(?:ure)?\.?)\s*(?:S?\d+[A-Za-z]?|[IVX]+)\b",
            prefix,
            flags=re.IGNORECASE,
        )
    )
    return matches[-1].group(0) if matches else "body text"


def find_field_evidence(
    document: DocumentArtifact,
    field: str,
    patterns: Iterable[str],
) -> FieldEvidence:
    for page in document.pages:
        page_text = _searchable_text(page.text)
        for pattern in patterns:
            match = re.search(pattern, page_text, flags=re.IGNORECASE)
            if match:
                return FieldEvidence(
                    field=field,
                    status="detected",
                    page=page.page_number,
                    locator=_locator(page_text, match.start()),
                    quote=_quote_window(
                        page_text,
                        match.start(),
                        match.end(),
                    ),
                )
    return FieldEvidence(
        field=field,
        status="not_detected",
        page=None,
        locator="",
        quote="",
    )


def infer_doi(document: DocumentArtifact, fallback: str = "") -> str:
    if fallback:
        return fallback.strip().lower()
    early_text = "\n".join(page.text for page in document.pages[:3])
    match = re.search(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", early_text, re.I)
    if not match:
        return ""
    return match.group(0).rstrip(".,);").lower()


def infer_title(document: DocumentArtifact, fallback: str = "") -> str:
    if fallback:
        return fallback.strip()
    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in document.pages[0].text.splitlines()
        if len(re.sub(r"\s+", " ", line).strip()) >= 20
    ]
    return lines[0][:300] if lines else document.source_name


def _exclusion_reason(title: str, early_text: str = "") -> str:
    for reason, patterns in EXCLUSION_PATTERNS.items():
        haystack = (
            title
            if reason in {
                "review_or_meta_analysis",
                "secondary_prediction_only",
            }
            else f"{title} {early_text}"
        )
        if any(re.search(pattern, haystack, re.I) for pattern in patterns):
            return reason
    return ""


def _review_risk(title: str, early_text: str) -> str:
    if not _exclusion_reason(title):
        if any(
            re.search(pattern, early_text, re.I)
            for pattern in EXCLUSION_PATTERNS["secondary_prediction_only"]
        ):
            return "prediction_language_outside_title"
    return ""


def screen_fulltext(
    path: str | Path,
    *,
    metadata: dict[str, Any] | None = None,
) -> FulltextScreen:
    metadata = metadata or {}
    document = ingest_document(path)
    doi = infer_doi(document, str(metadata.get("doi") or ""))
    title = infer_title(document, str(metadata.get("title") or ""))
    paper_id = str(metadata.get("paper_id") or doi or document.document_id)
    evidence = tuple(
        find_field_evidence(document, field, patterns)
        for field, patterns in FIELD_PATTERNS.items()
    )
    detected = {item.field for item in evidence if item.status == "detected"}
    core_fields = {
        "solid_waste_input",
        "cementitious_matrix",
        "mixture_composition",
        "curing_age",
        "compressive_strength",
        "compressive_strength_28d",
    }
    early_text = " ".join(page.text for page in document.pages[:2])
    exclusion = _exclusion_reason(title, early_text)
    review_risk = _review_risk(title, early_text)
    if exclusion:
        decision = "exclude_candidate"
    elif review_risk:
        decision = "needs_review"
        exclusion = review_risk
    elif core_fields.issubset(detected):
        decision = "include_candidate"
    else:
        decision = "needs_review"

    readiness_fields = {
        "mixture_composition",
        "water_or_activator",
        "curing_age",
        "compressive_strength_28d",
    }
    readiness_detected = len(readiness_fields & detected)
    if decision == "exclude_candidate":
        readiness = "out_of_scope"
    elif readiness_detected == len(readiness_fields):
        readiness = "ready_for_record_extraction"
    elif readiness_detected >= 3:
        readiness = "partial_needs_table_or_figure_review"
    else:
        readiness = "insufficient_machine_readable_fields"

    return FulltextScreen(
        paper_id=paper_id,
        doi=doi,
        title=title,
        source_path=str(Path(path)),
        sha256=document.sha256,
        page_count=len(document.pages),
        char_count=document.char_count,
        screening_decision=decision,
        exclusion_reason=exclusion,
        core_field_coverage=len(core_fields & detected),
        core_field_total=len(core_fields),
        extraction_readiness=readiness,
        evidence=evidence,
    )


def load_metadata(path: str | Path) -> dict[str, dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    by_key: dict[str, dict[str, str]] = {}
    for row in rows:
        for key in (row.get("doi", ""), row.get("paper_id", "")):
            normalized = str(key or "").strip().lower()
            if normalized:
                by_key[normalized] = row
    return by_key


def metadata_for_pdf(
    pdf_path: Path,
    *,
    download_rows: Iterable[dict[str, str]],
    metadata_index: dict[str, dict[str, str]],
) -> dict[str, str]:
    normalized_path = str(pdf_path).replace("\\", "/")
    for row in download_rows:
        if str(row.get("local_path") or "").replace("\\", "/") == normalized_path:
            key = str(row.get("doi") or row.get("paper_id") or "").lower()
            return dict(metadata_index.get(key, row))
    filename_doi = pdf_path.name.split("_", 1)[0].replace("_", "/")
    return dict(metadata_index.get(filename_doi.lower(), {}))


def write_screening_outputs(
    screens: Iterable[FulltextScreen],
    output_dir: str | Path,
) -> dict[str, Any]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    screens = list(screens)
    summary_fields = [
        "paper_id",
        "doi",
        "title",
        "source_path",
        "sha256",
        "page_count",
        "char_count",
        "screening_decision",
        "exclusion_reason",
        "core_field_coverage",
        "core_field_total",
        "extraction_readiness",
    ]
    with (output / "fulltext_screening.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=summary_fields)
        writer.writeheader()
        for screen in screens:
            row = asdict(screen)
            row.pop("evidence")
            writer.writerow(row)

    with (output / "field_coverage.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "paper_id",
                "doi",
                "field",
                "status",
                "page",
                "locator",
                "quote",
            ],
        )
        writer.writeheader()
        for screen in screens:
            for item in screen.evidence:
                writer.writerow(
                    {
                        "paper_id": screen.paper_id,
                        "doi": screen.doi,
                        **asdict(item),
                    }
                )

    decision_counts = Counter(item.screening_decision for item in screens)
    readiness_counts = Counter(item.extraction_readiness for item in screens)
    audit = {
        "screened_pdfs": len(screens),
        "decision_counts": dict(sorted(decision_counts.items())),
        "readiness_counts": dict(sorted(readiness_counts.items())),
        "include_candidate_papers": [
            item.paper_id
            for item in screens
            if item.screening_decision == "include_candidate"
        ],
        "needs_review_papers": [
            item.paper_id
            for item in screens
            if item.screening_decision == "needs_review"
        ],
        "excluded_papers": [
            {
                "paper_id": item.paper_id,
                "reason": item.exclusion_reason,
            }
            for item in screens
            if item.screening_decision == "exclude_candidate"
        ],
        "benchmark_role": "pilot_screening_development",
        "formal_inclusion_status": "machine_candidate_prioritization_only",
        "prohibited_uses": [
            "formal_inclusion_decision",
            "RQ1_extraction_result",
            "gold_standard",
            "sealed_test",
            "unseen_generalization_evidence",
        ],
    }
    (output / "fulltext_screening_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return audit
