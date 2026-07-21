from __future__ import annotations

import json
import math
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .evidence_readiness import EvidenceAnchor, ReportedOutcome
from .generic_schema import DocumentArtifact
from .ingest import ingest_document, locate_quote
from .llm_client import LLMClient


NUMBER_PATTERN = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RawQuestionPacket(StrictModel):
    status: Literal["candidate", "abstained"]
    scientific_question: str
    outcome_kind: Literal["scalar", "range"]
    outcome_values: list[float]
    outcome_unit_or_type: str | None
    outcome_basis: str | None
    evidence_page: int | None
    evidence_locator: str
    evidence_quote: str
    required_keywords: list[str]
    selection_reason: str
    abstention_reason: str | None


class QuestionPacket(StrictModel):
    packet_id: str
    document_id: str
    scientific_question: str
    required_keywords: list[str]
    reference_outcome: ReportedOutcome
    machine_provisional_not_gold: bool = True
    selection_reason: str


class QuestionPacketRunResult(StrictModel):
    run_id: str
    document_id: str
    status: Literal["completed", "needs_review", "abstained", "failed"]
    source_sha256: str
    model_mode: str
    model_id: str
    question_packet_path: str | None
    review_items: list[str]
    abstention_reason: str | None
    machine_provisional_not_gold: bool = True
    audit_log: list[dict[str, Any]]


def _model_attr(client: Any, name: str, fallback: str) -> str:
    value = getattr(client, name, fallback)
    return str(value() if callable(value) else value)


def _write_json(path: Path, value: Any) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _portable_path(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def _normalise(text: str) -> str:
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


def _select_source_text(
    document: DocumentArtifact,
    *,
    max_chars: int,
) -> tuple[str, list[int]]:
    if document.char_count <= max_chars:
        return document.source_text, [
            page.page_number for page in document.pages
        ]
    keywords = {
        "results": 8,
        "result": 4,
        "discussion": 3,
        "conclusion": 6,
        "yield": 7,
        "recovery": 7,
        "conversion": 6,
        "selectivity": 6,
        "capacity": 5,
        "removal": 5,
        "strength": 5,
        "efficiency": 5,
        "production": 4,
        "permeance": 5,
        "emission": 4,
        "cost": 4,
        "maximum": 4,
        "minimum": 4,
        "optimal": 5,
        "optimum": 5,
        "table": 2,
        "figure": 2,
    }
    scored: list[tuple[int, int, str]] = []
    for page in document.pages:
        normalized = page.text.casefold()
        score = sum(
            weight * normalized.count(keyword)
            for keyword, weight in keywords.items()
        )
        score += min(len(NUMBER_PATTERN.findall(page.text)), 30)
        if page.page_number == 1:
            score += 20
        if "references" in normalized[:400]:
            score -= 2_000
        scored.append((score, page.page_number, page.text))
    selected: list[tuple[int, str]] = []
    used = 0
    for _, page_number, text in sorted(
        scored,
        key=lambda item: (-item[0], item[1]),
    ):
        block = f"[PAGE {page_number}]\n{text}\n\n"
        if used + len(block) > max_chars:
            continue
        selected.append((page_number, text))
        used += len(block)
        if used >= max_chars:
            break
    selected.sort()
    return (
        "\n\n".join(
            f"[PAGE {page_number}]\n{text}"
            for page_number, text in selected
        ),
        [page_number for page_number, _ in selected],
    )


def _question_packet_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "status": {
                "type": "string",
                "enum": ["candidate", "abstained"],
            },
            "scientific_question": {"type": "string"},
            "outcome_kind": {
                "type": "string",
                "enum": ["scalar", "range"],
            },
            "outcome_values": {
                "type": "array",
                "items": {"type": "number"},
            },
            "outcome_unit_or_type": {
                "type": ["string", "null"],
            },
            "outcome_basis": {"type": ["string", "null"]},
            "evidence_page": {"type": ["integer", "null"]},
            "evidence_locator": {"type": "string"},
            "evidence_quote": {"type": "string"},
            "required_keywords": {
                "type": "array",
                "items": {"type": "string"},
            },
            "selection_reason": {"type": "string"},
            "abstention_reason": {"type": ["string", "null"]},
        },
        "required": [
            "status",
            "scientific_question",
            "outcome_kind",
            "outcome_values",
            "outcome_unit_or_type",
            "outcome_basis",
            "evidence_page",
            "evidence_locator",
            "evidence_quote",
            "required_keywords",
            "selection_reason",
            "abstention_reason",
        ],
        "additionalProperties": False,
    }


def _build_prompt(
    document: DocumentArtifact,
    source_text: str,
) -> tuple[str, str]:
    system = (
        "You construct one prospective quantitative evaluation question from "
        "an original solid-waste valorization research article. This is item "
        "construction, not the tested extraction Agent. Select one central "
        "result reported by the authors, not a background value or a value "
        "quoted from another study. The result must be a scalar or a numeric "
        "range with an explicit unit or quantitative type, an explicit basis "
        "or denominator, and one contiguous verbatim quote on one declared "
        "page. Prefer results in the abstract, Results, Discussion or "
        "Conclusion. Do not use a Methods-only operating setting as the "
        "outcome. Draft one narrow natural-language scientific question that "
        "identifies the waste-derived material or feed, valorization route, "
        "outcome metric and any condition needed to make the answer unique. "
        "The question must not reveal the numeric answer. Return two to four "
        "short required_keywords. Every required keyword must occur verbatim "
        "in the evidence quote, must contain letters, and must not be only a "
        "number or unit. The keyword set should jointly identify the material "
        "or product and metric rather than using generic words alone. Copy "
        "the evidence quote exactly without ellipses or paraphrase. Never "
        "infer a unit, basis, condition or numeric value. "
        "outcome_unit_or_type must be the exact compact unit token or "
        "quantitative type shown in the quote, for example %, mg g−1 or MPa; "
        "do not combine the unit with the metric name. outcome_basis must be "
        "a short exact phrase present in the quote that identifies the metric "
        "or denominator, for example lithium recovery, dry mass or 28-day "
        "compressive strength. Every material, route or condition used in the "
        "question to distinguish this answer from another result must also "
        "appear in the same evidence quote and be represented in "
        "required_keywords. Every required keyword must occur in both the "
        "question and quote. Do not add identifying context from another "
        "sentence. Use status=abstained "
        "when no suitable scalar or range can be supported by one exact quote."
    )
    user = (
        f"DOCUMENT_ID: {document.document_id}\n"
        "Construct one provisional question packet from the following source. "
        "The packet is machine-provisional and will be deterministically "
        "verified before it can be frozen.\n\nSOURCE:\n"
        f"{source_text}"
    )
    return system, user


def _raw_packet_issues(
    raw: RawQuestionPacket,
    document: DocumentArtifact,
) -> tuple[list[str], EvidenceAnchor | None]:
    if raw.status == "abstained":
        return [], None
    issues: list[str] = []
    if raw.outcome_kind == "scalar" and len(raw.outcome_values) != 1:
        issues.append("scalar_requires_one_value")
    if raw.outcome_kind == "range" and len(raw.outcome_values) != 2:
        issues.append("range_requires_two_values")
    if not raw.outcome_values or any(
        not math.isfinite(float(value)) for value in raw.outcome_values
    ):
        issues.append("outcome_values_invalid")
    if not raw.outcome_unit_or_type:
        issues.append("outcome_unit_or_type_missing")
    if not raw.outcome_basis:
        issues.append("outcome_basis_missing")
    if not raw.scientific_question.strip():
        issues.append("scientific_question_missing")
    normalized_question = _normalise(raw.scientific_question)
    for value in raw.outcome_values:
        value_text = format(float(value), "g").casefold()
        if re.search(
            rf"(?<![\w.]){re.escape(value_text)}(?![\w.])",
            normalized_question,
        ):
            issues.append("numeric_answer_leaked_into_question")
            break
    keywords = list(
        dict.fromkeys(
            keyword.strip()
            for keyword in raw.required_keywords
            if keyword.strip()
        )
    )
    if not 2 <= len(keywords) <= 4:
        issues.append("required_keyword_count_out_of_range")
    normalized_quote = _normalise(raw.evidence_quote)
    normalized_question = _normalise(raw.scientific_question)
    if (
        raw.outcome_unit_or_type
        and _normalise(raw.outcome_unit_or_type) not in normalized_quote
    ):
        issues.append("outcome_unit_or_type_not_in_quote")
    if (
        raw.outcome_basis
        and _normalise(raw.outcome_basis) not in normalized_quote
    ):
        issues.append("outcome_basis_not_in_quote")
    for keyword in keywords:
        normalized_keyword = _normalise(keyword)
        if not any(character.isalpha() for character in normalized_keyword):
            issues.append(f"keyword_without_letters:{keyword}")
        if normalized_keyword not in normalized_quote:
            issues.append(f"keyword_not_in_quote:{keyword}")
        if normalized_keyword not in normalized_question:
            issues.append(f"keyword_not_in_question:{keyword}")
    verified, note, matched_page = locate_quote(
        document,
        page=raw.evidence_page,
        quote=raw.evidence_quote,
    )
    evidence = EvidenceAnchor(
        page=matched_page,
        locator=raw.evidence_locator,
        table_or_figure=None,
        quote=raw.evidence_quote,
        verified=verified,
        verification_note=note,
    )
    if not verified:
        issues.append("evidence_quote_not_verified")
    quote_numbers = [
        float(value) for value in NUMBER_PATTERN.findall(normalized_quote)
    ]
    for expected in raw.outcome_values:
        if not any(
            abs(candidate - float(expected)) <= 1e-6
            for candidate in quote_numbers
        ):
            issues.append(f"outcome_value_not_in_quote:{expected}")
    return list(dict.fromkeys(issues)), evidence


def run_question_packet_builder(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    client: LLMClient | Any | None = None,
    max_retries: int = 1,
    max_source_chars: int = 60_000,
) -> QuestionPacketRunResult:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    document = ingest_document(input_path)
    _write_json(output / "document.json", document)
    model_client = client or LLMClient()
    model_mode = _model_attr(model_client, "mode", "custom_client")
    model_id = _model_attr(model_client, "model", "custom_model")
    run_id = f"question_packet_run_{uuid.uuid4().hex[:16]}"
    audit: list[dict[str, Any]] = [
        {
            "event": "ingest",
            "document_id": document.document_id,
            "sha256": document.sha256,
            "pages": len(document.pages),
            "char_count": document.char_count,
        }
    ]
    if document.scanned_pdf_suspected:
        result = QuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="abstained",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            question_packet_path=None,
            review_items=["OCR required"],
            abstention_reason="scanned_pdf_without_ocr",
            audit_log=audit,
        )
        _write_json(output / "question_packet_run_result.json", result)
        return result
    available = getattr(model_client, "available", True)
    if callable(available):
        available = available()
    if not available:
        result = QuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="abstained",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            question_packet_path=None,
            review_items=["authenticated model required"],
            abstention_reason="model_unavailable",
            audit_log=audit,
        )
        _write_json(output / "question_packet_run_result.json", result)
        return result
    source_text, selected_pages = _select_source_text(
        document,
        max_chars=max(4_000, max_source_chars),
    )
    audit.append(
        {
            "event": "select_source_pages",
            "selected_pages": selected_pages,
            "selected_chars": len(source_text),
        }
    )
    system, user = _build_prompt(document, source_text)
    best_raw: RawQuestionPacket | None = None
    best_issues: list[str] = []
    best_evidence: EvidenceAnchor | None = None
    errors: list[str] = []
    for attempt in range(1, max_retries + 2):
        try:
            payload = model_client.chat_json_schema(
                system,
                user,
                _question_packet_schema(),
                schema_name="prospective_question_packet",
                temperature=0.0,
            )
            raw = RawQuestionPacket.model_validate(payload)
            if raw.status == "abstained":
                audit.append(
                    {
                        "event": "model_abstained",
                        "attempt": attempt,
                        "reason": raw.abstention_reason,
                    }
                )
                result = QuestionPacketRunResult(
                    run_id=run_id,
                    document_id=document.document_id,
                    status="abstained",
                    source_sha256=document.sha256,
                    model_mode=model_mode,
                    model_id=model_id,
                    question_packet_path=None,
                    review_items=[],
                    abstention_reason=(
                        raw.abstention_reason
                        or "no_suitable_scalar_or_range"
                    ),
                    audit_log=audit,
                )
                _write_json(
                    output / "question_packet_run_result.json",
                    result,
                )
                return result
            issues, evidence = _raw_packet_issues(raw, document)
            audit.append(
                {
                    "event": "validate_candidate",
                    "attempt": attempt,
                    "issues": issues,
                }
            )
            if best_raw is None or len(issues) < len(best_issues):
                best_raw = raw
                best_issues = issues
                best_evidence = evidence
            if not issues:
                break
        except (RuntimeError, ValidationError, ValueError) as exc:
            errors.append(str(exc))
            audit.append(
                {
                    "event": "candidate_generation_failed",
                    "attempt": attempt,
                    "error": str(exc),
                }
            )
    if best_raw is None or best_evidence is None:
        result = QuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="failed",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            question_packet_path=None,
            review_items=errors,
            abstention_reason=None,
            audit_log=audit,
        )
        _write_json(output / "question_packet_run_result.json", result)
        return result
    if best_issues:
        _write_json(
            output / "question_packet_candidate.json",
            best_raw,
        )
        result = QuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="needs_review",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            question_packet_path=None,
            review_items=best_issues,
            abstention_reason=None,
            audit_log=audit,
        )
        _write_json(output / "question_packet_run_result.json", result)
        return result
    packet = QuestionPacket(
        packet_id=f"question_packet_{uuid.uuid4().hex[:16]}",
        document_id=document.document_id,
        scientific_question=best_raw.scientific_question.strip(),
        required_keywords=list(
            dict.fromkeys(
                keyword.strip()
                for keyword in best_raw.required_keywords
                if keyword.strip()
            )
        ),
        reference_outcome=ReportedOutcome(
            kind=best_raw.outcome_kind,
            values=list(best_raw.outcome_values),
            unit_or_type=best_raw.outcome_unit_or_type,
            basis=best_raw.outcome_basis,
            evidence=best_evidence,
        ),
        selection_reason=best_raw.selection_reason,
    )
    packet_path = output / "question_packet.json"
    _write_json(packet_path, packet)
    result = QuestionPacketRunResult(
        run_id=run_id,
        document_id=document.document_id,
        status="completed",
        source_sha256=document.sha256,
        model_mode=model_mode,
        model_id=model_id,
        question_packet_path=_portable_path(packet_path),
        review_items=[],
        abstention_reason=None,
        audit_log=audit,
    )
    _write_json(output / "question_packet_run_result.json", result)
    return result
