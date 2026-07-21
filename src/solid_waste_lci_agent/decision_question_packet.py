from __future__ import annotations

import json
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .claim_agent import _select_source_text
from .generic_schema import DocumentArtifact
from .ingest import ingest_document, locate_quote
from .llm_client import LLMClient


DecisionType = Literal[
    "top1_choice",
    "ranking",
    "optimum",
    "curve_extremum",
    "hotspot",
]
NUMBER_PATTERN = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RawDecisionEvidence(StrictModel):
    page: int | None = Field(default=None, ge=1)
    locator: str
    table_or_figure: str | None
    quote: str


class RawOptimumParameter(StrictModel):
    name: str
    value: float | int | str
    unit: str | None


class RawDecisionQuestionPacket(StrictModel):
    status: Literal["candidate", "abstained"]
    source_is_original_research: bool
    scientific_question: str
    decision_type: DecisionType
    reference_choice: str | None
    reference_ranking: list[str]
    reference_optimum_parameters: list[RawOptimumParameter]
    outcome_metric: str | None
    alternatives: list[str]
    required_keywords: list[str]
    evidence: list[RawDecisionEvidence]
    selection_reason: str
    abstention_reason: str | None


class DecisionEvidence(StrictModel):
    page: int | None = Field(default=None, ge=1)
    locator: str
    table_or_figure: str | None
    quote: str
    verified: bool
    verification_note: str


class DecisionQuestionPacket(StrictModel):
    packet_id: str
    document_id: str
    scientific_question: str
    decision_type: DecisionType
    reference_choice: str | None
    reference_ranking: list[str]
    reference_optimum_parameters: list[RawOptimumParameter]
    outcome_metric: str | None
    alternatives: list[str]
    required_keywords: list[str]
    evidence: list[DecisionEvidence]
    machine_provisional_not_gold: bool = True
    selection_reason: str


class DecisionQuestionPacketRunResult(StrictModel):
    run_id: str
    document_id: str
    status: Literal["completed", "needs_review", "abstained", "failed"]
    source_sha256: str
    model_mode: str
    model_id: str
    decision_question_packet_path: str | None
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
    text = unicodedata.normalize("NFKC", str(text))
    text = text.replace("\u00ad", "")
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def decision_question_schema() -> dict[str, Any]:
    evidence = {
        "type": "object",
        "properties": {
            "page": {"type": ["integer", "null"]},
            "locator": {"type": "string"},
            "table_or_figure": {"type": ["string", "null"]},
            "quote": {"type": "string"},
        },
        "required": [
            "page",
            "locator",
            "table_or_figure",
            "quote",
        ],
        "additionalProperties": False,
    }
    parameter = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "value": {
                "type": ["number", "integer", "string"],
            },
            "unit": {"type": ["string", "null"]},
        },
        "required": ["name", "value", "unit"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "status": {
                "type": "string",
                "enum": ["candidate", "abstained"],
            },
            "source_is_original_research": {"type": "boolean"},
            "scientific_question": {"type": "string"},
            "decision_type": {
                "type": "string",
                "enum": [
                    "top1_choice",
                    "ranking",
                    "optimum",
                    "curve_extremum",
                    "hotspot",
                ],
            },
            "reference_choice": {"type": ["string", "null"]},
            "reference_ranking": {
                "type": "array",
                "items": {"type": "string"},
            },
            "reference_optimum_parameters": {
                "type": "array",
                "items": parameter,
            },
            "outcome_metric": {"type": ["string", "null"]},
            "alternatives": {
                "type": "array",
                "items": {"type": "string"},
            },
            "required_keywords": {
                "type": "array",
                "items": {"type": "string"},
            },
            "evidence": {
                "type": "array",
                "items": evidence,
            },
            "selection_reason": {"type": "string"},
            "abstention_reason": {"type": ["string", "null"]},
        },
        "required": [
            "status",
            "source_is_original_research",
            "scientific_question",
            "decision_type",
            "reference_choice",
            "reference_ranking",
            "reference_optimum_parameters",
            "outcome_metric",
            "alternatives",
            "required_keywords",
            "evidence",
            "selection_reason",
            "abstention_reason",
        ],
        "additionalProperties": False,
    }


def _build_prompt(
    document: DocumentArtifact,
    source_text: str,
    *,
    provisional_decision_type: str,
    provisional_page: int,
    provisional_quote: str,
) -> tuple[str, str]:
    system = (
        "You construct one answer-hidden engineering decision question from "
        "an original solid-waste valorization research article. The question "
        "will later be given to a tested Agent, while your reference payload "
        "will be withheld. Select only an original result produced by this "
        "article. Reject review articles, cited background values, literature "
        "summaries, methods-only settings, spectroscopy peak assignments and "
        "figure-caption logistics. The navigation hint may be wrong and is "
        "not Gold. A valid item must ask for an author-reported preferred "
        "route, material, condition, ranking, curve extremum or environmental "
        "or cost hotspot. The decision must affect an engineering choice, not "
        "merely identify any large number. Use one to three contiguous exact "
        "quotes from declared pages. Never paraphrase evidence. "
        "For top1_choice, reference_choice is the winning alternative and "
        "alternatives contains at least two compared alternatives. For "
        "ranking, reference_ranking contains at least two items from best to "
        "worst. For optimum or curve_extremum, include the selected condition "
        "or extremum in reference_choice and list every required numeric "
        "parameter in reference_optimum_parameters. For hotspot, "
        "reference_choice is the dominant contributor. The scientific "
        "question must identify the material or waste, route, outcome metric "
        "and comparison context but must not reveal the answer, winning "
        "alternative, ranking or optimum numeric values. Use two to five "
        "required_keywords that occur verbatim in both the question and the "
        "combined evidence. Set status=abstained if the article is a review, "
        "the result is cited from another work, the decision is not explicit, "
        "the evidence is insufficient, or the question would require "
        "calculation or inference."
    )
    user = (
        f"DOCUMENT_ID: {document.document_id}\n"
        "PROVISIONAL_NAVIGATION_HINT_NOT_GOLD:\n"
        f"- decision_type: {provisional_decision_type}\n"
        f"- page: {provisional_page}\n"
        f"- quote: {provisional_quote}\n\n"
        "Construct one machine-provisional decision item from the article. "
        "Do not trust the hint if it is cited background, a review statement "
        "or not an engineering decision.\n\nARTICLE:\n"
        f"{source_text}"
    )
    return system, user


def _answer_numbers(raw: RawDecisionQuestionPacket) -> list[str]:
    values = []
    if raw.reference_choice:
        values.extend(NUMBER_PATTERN.findall(raw.reference_choice))
    for item in raw.reference_optimum_parameters:
        values.extend(NUMBER_PATTERN.findall(str(item.value)))
    return values


def _validate_raw(
    raw: RawDecisionQuestionPacket,
    document: DocumentArtifact,
) -> tuple[list[str], list[DecisionEvidence]]:
    if raw.status == "abstained":
        return [], []
    issues: list[str] = []
    if not raw.source_is_original_research:
        issues.append("source_not_original_research")
    if not raw.scientific_question.strip():
        issues.append("scientific_question_missing")
    if not raw.outcome_metric:
        issues.append("outcome_metric_missing")
    if not raw.evidence or len(raw.evidence) > 3:
        issues.append("evidence_span_count_out_of_range")
    if "..." in " ".join(item.quote for item in raw.evidence):
        issues.append("evidence_contains_ellipsis")

    if raw.decision_type == "top1_choice":
        if not raw.reference_choice:
            issues.append("top1_reference_choice_missing")
        if len(raw.alternatives) < 2:
            issues.append("top1_requires_two_alternatives")
    elif raw.decision_type == "ranking":
        if len(raw.reference_ranking) < 2:
            issues.append("ranking_requires_two_items")
    elif raw.decision_type in {"optimum", "curve_extremum"}:
        if not raw.reference_choice:
            issues.append("extremum_reference_choice_missing")
        if not raw.reference_optimum_parameters:
            issues.append("extremum_parameters_missing")
    elif raw.decision_type == "hotspot":
        if not raw.reference_choice:
            issues.append("hotspot_reference_choice_missing")

    keywords = list(
        dict.fromkeys(
            keyword.strip()
            for keyword in raw.required_keywords
            if keyword.strip()
        )
    )
    if not 2 <= len(keywords) <= 5:
        issues.append("required_keyword_count_out_of_range")
    question = _normalise(raw.scientific_question)
    combined_quote = _normalise(
        " ".join(item.quote for item in raw.evidence)
    )
    for keyword in keywords:
        normalized = _normalise(keyword)
        if not any(character.isalpha() for character in normalized):
            issues.append(f"keyword_without_letters:{keyword}")
        if normalized not in question:
            issues.append(f"keyword_not_in_question:{keyword}")
        if normalized not in combined_quote:
            issues.append(f"keyword_not_in_evidence:{keyword}")

    for value in _answer_numbers(raw):
        if re.search(
            rf"(?<![\w.]){re.escape(value)}(?![\w.])",
            question,
        ):
            issues.append(f"answer_number_leaked_into_question:{value}")

    verified_evidence = []
    for index, evidence in enumerate(raw.evidence, start=1):
        verified, note, matched_page = locate_quote(
            document,
            page=evidence.page,
            quote=evidence.quote,
        )
        verified_evidence.append(
            DecisionEvidence(
                page=matched_page,
                locator=evidence.locator,
                table_or_figure=evidence.table_or_figure,
                quote=evidence.quote,
                verified=verified,
                verification_note=note,
            )
        )
        if not verified:
            issues.append(f"evidence_quote_not_verified:{index}")

    return list(dict.fromkeys(issues)), verified_evidence


def run_decision_question_packet_builder(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    provisional_decision_type: str,
    provisional_page: int,
    provisional_quote: str,
    client: LLMClient | Any | None = None,
    max_retries: int = 1,
    max_source_chars: int = 60_000,
) -> DecisionQuestionPacketRunResult:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    document = ingest_document(input_path)
    model_client = client or LLMClient()
    model_mode = _model_attr(model_client, "mode", "custom_client")
    model_id = _model_attr(model_client, "model", "custom_model")
    run_id = f"decision_question_run_{uuid.uuid4().hex[:16]}"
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
        result = DecisionQuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="abstained",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            decision_question_packet_path=None,
            review_items=["OCR required"],
            abstention_reason="scanned_pdf_without_ocr",
            audit_log=audit,
        )
        _write_json(output / "decision_question_run_result.json", result)
        return result
    available = getattr(model_client, "available", True)
    if callable(available):
        available = available()
    if not available:
        result = DecisionQuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="abstained",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            decision_question_packet_path=None,
            review_items=["authenticated model required"],
            abstention_reason="model_unavailable",
            audit_log=audit,
        )
        _write_json(output / "decision_question_run_result.json", result)
        return result

    source_text, selected_pages = _select_source_text(
        document,
        max_chars=max(4_000, max_source_chars),
        scientific_question=provisional_quote,
    )
    audit.append(
        {
            "event": "select_source_pages",
            "selected_pages": selected_pages,
            "selected_chars": len(source_text),
            "provisional_hint_page": provisional_page,
        }
    )
    system, user = _build_prompt(
        document,
        source_text,
        provisional_decision_type=provisional_decision_type,
        provisional_page=provisional_page,
        provisional_quote=provisional_quote,
    )
    best_raw = None
    best_issues: list[str] = []
    best_evidence: list[DecisionEvidence] = []
    for attempt in range(1, max(1, max_retries) + 2):
        try:
            raw = RawDecisionQuestionPacket.model_validate(
                model_client.chat_json_schema(
                    system,
                    user,
                    decision_question_schema(),
                    schema_name="decision_question_packet",
                    temperature=0.0,
                )
            )
        except (ValidationError, ValueError, RuntimeError) as exc:
            audit.append(
                {
                    "event": "construct_decision_question",
                    "attempt": attempt,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        if raw.status == "abstained":
            result = DecisionQuestionPacketRunResult(
                run_id=run_id,
                document_id=document.document_id,
                status="abstained",
                source_sha256=document.sha256,
                model_mode=model_mode,
                model_id=model_id,
                decision_question_packet_path=None,
                review_items=[],
                abstention_reason=(
                    raw.abstention_reason
                    or "no_valid_original_decision_item"
                ),
                audit_log=[
                    *audit,
                    {
                        "event": "construct_decision_question",
                        "attempt": attempt,
                        "status": "abstained",
                    },
                ],
            )
            _write_json(
                output / "decision_question_run_result.json",
                result,
            )
            return result
        issues, evidence = _validate_raw(raw, document)
        audit.append(
            {
                "event": "construct_decision_question",
                "attempt": attempt,
                "status": "candidate",
                "decision_type": raw.decision_type,
                "issue_count": len(issues),
                "issues": issues,
            }
        )
        if best_raw is None or len(issues) < len(best_issues):
            best_raw = raw
            best_issues = issues
            best_evidence = evidence
        if not issues:
            break

    if best_raw is None:
        result = DecisionQuestionPacketRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="failed",
            source_sha256=document.sha256,
            model_mode=model_mode,
            model_id=model_id,
            decision_question_packet_path=None,
            review_items=["all model attempts failed"],
            abstention_reason=None,
            audit_log=audit,
        )
        _write_json(output / "decision_question_run_result.json", result)
        return result

    packet = DecisionQuestionPacket(
        packet_id=f"decision_packet_{uuid.uuid4().hex[:16]}",
        document_id=document.document_id,
        scientific_question=best_raw.scientific_question,
        decision_type=best_raw.decision_type,
        reference_choice=best_raw.reference_choice,
        reference_ranking=best_raw.reference_ranking,
        reference_optimum_parameters=(
            best_raw.reference_optimum_parameters
        ),
        outcome_metric=best_raw.outcome_metric,
        alternatives=best_raw.alternatives,
        required_keywords=best_raw.required_keywords,
        evidence=best_evidence,
        selection_reason=best_raw.selection_reason,
    )
    packet_path = output / "decision_question_packet.json"
    _write_json(packet_path, packet)
    result = DecisionQuestionPacketRunResult(
        run_id=run_id,
        document_id=document.document_id,
        status="completed" if not best_issues else "needs_review",
        source_sha256=document.sha256,
        model_mode=model_mode,
        model_id=model_id,
        decision_question_packet_path=_portable_path(packet_path),
        review_items=best_issues,
        abstention_reason=None,
        audit_log=audit,
    )
    _write_json(output / "decision_question_run_result.json", result)
    return result
