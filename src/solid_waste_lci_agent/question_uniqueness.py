from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

from .evidence_readiness import ReportedOutcome
from .ingest import ingest_document, locate_quote
from .question_packet import QuestionPacket


NUMBER_PATTERN = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


def normalize_anchor_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00ad", "")
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(
        r"(?<=[A-Za-z])-\s*\n\s*(?=[A-Za-z])",
        "",
        text,
    )
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def _numeric_values(outcome: ReportedOutcome) -> list[float] | None:
    values: list[float] = []
    for value in outcome.values:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            return None
        values.append(float(value))
    return values


def _unit_spans(sentence: str, unit: str) -> list[dict[str, Any]]:
    normalized = normalize_anchor_text(sentence)
    normalized_unit = normalize_anchor_text(unit)
    if not normalized_unit:
        return []
    unit_pattern = re.escape(normalized_unit).replace(r"\ ", r"\s*")
    pattern = re.compile(
        rf"(?P<central>[-+]?\d+(?:\.\d+)?)"
        rf"(?:(?P<range>\s*(?:-|to)\s*"
        rf"(?P<upper>[-+]?\d+(?:\.\d+)?))"
        rf"|(?P<uncertainty>\s*±\s*"
        rf"(?P<error>[-+]?\d+(?:\.\d+)?)))?"
        rf"\s*{unit_pattern}"
    )
    rows: list[dict[str, Any]] = []
    for match in pattern.finditer(normalized):
        rows.append(
            {
                "start": match.start(),
                "end": match.end(),
                "values": (
                    [
                        float(match.group("central")),
                        float(match.group("upper")),
                    ]
                    if match.group("range")
                    else [float(match.group("central"))]
                ),
                "reported_uncertainty": (
                    float(match.group("error"))
                    if match.group("uncertainty")
                    else None
                ),
                "text": match.group(),
            }
        )
    return rows


def _nearest_basis_spans(
    sentence: str,
    *,
    unit: str,
    basis: str,
) -> list[dict[str, Any]]:
    normalized = normalize_anchor_text(sentence)
    basis_text = normalize_anchor_text(basis)
    basis_positions = [
        match.start()
        for match in re.finditer(re.escape(basis_text), normalized)
    ]
    spans = _unit_spans(sentence, unit)
    if not basis_positions or not spans:
        return []
    for span in spans:
        center = (span["start"] + span["end"]) / 2
        span["basis_distance"] = min(
            abs(center - position) for position in basis_positions
        )
    minimum = min(span["basis_distance"] for span in spans)
    return [
        span
        for span in spans
        if abs(span["basis_distance"] - minimum) <= 1e-9
    ]


def audit_packet_uniqueness(
    source_path: str | Path,
    packet_path: str | Path,
) -> dict[str, Any]:
    packet = QuestionPacket.model_validate_json(
        Path(packet_path).read_text(encoding="utf-8")
    )
    document = ingest_document(source_path)
    outcome = packet.reference_outcome
    expected = _numeric_values(outcome)
    quote_verified, quote_note, quote_page = locate_quote(
        document,
        page=outcome.evidence.page,
        quote=outcome.evidence.quote,
    )
    keywords = [
        normalize_anchor_text(keyword)
        for keyword in packet.required_keywords
    ]
    sentences = re.split(
        r"(?<=[.!?])\s+",
        normalize_anchor_text(document.source_text),
    )
    candidate_evidence: list[dict[str, Any]] = []
    for sentence in sentences:
        if not sentence or not all(
            keyword in sentence for keyword in keywords
        ):
            continue
        spans = _nearest_basis_spans(
            sentence,
            unit=outcome.unit_or_type or "",
            basis=outcome.basis or "",
        )
        if not spans:
            continue
        candidate_evidence.append(
            {
                "values": [
                    value
                    for span in spans
                    for value in span["values"]
                ],
                "nearest_spans": spans,
                "sentence": sentence,
            }
        )
    candidates = sorted(
        {
            value
            for evidence in candidate_evidence
            for value in evidence["values"]
        }
    )
    if not quote_verified:
        status = "needs_review_reference_quote_not_verified"
    elif expected is None:
        status = "needs_review_non_numeric_reference"
    elif not candidates:
        status = "needs_review_no_semantic_unit_candidate"
    elif len(candidates) == len(set(expected)) and all(
        any(abs(candidate - value) <= 1e-6 for candidate in candidates)
        for value in expected
    ):
        status = "unique_numeric_candidate"
    else:
        status = "needs_review_multiple_or_mismatched_candidates"
    return {
        "packet_id": packet.packet_id,
        "document_id": packet.document_id,
        "scientific_question": packet.scientific_question,
        "reference_kind": outcome.kind,
        "reference_values": outcome.values,
        "unit_or_type": outcome.unit_or_type,
        "basis": outcome.basis,
        "required_keywords": packet.required_keywords,
        "reference_quote_verified": quote_verified,
        "reference_quote_verification_note": quote_note,
        "reference_quote_page": quote_page,
        "matching_sentence_count": len(candidate_evidence),
        "same_metric_numeric_candidates": candidates,
        "candidate_evidence": candidate_evidence,
        "status": status,
        "machine_provisional_not_gold": True,
    }
