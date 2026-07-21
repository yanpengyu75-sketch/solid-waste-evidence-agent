from __future__ import annotations

import math
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .claim_agent import _select_source_text
from .generic_schema import DocumentArtifact
from .ingest import locate_quote
from .llm_client import LLMClient


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


AnswerStatus = Literal["answered", "needs_review", "abstained"]
OutcomeKind = Literal[
    "scalar",
    "range",
    "replicates",
    "curve",
    "ranking",
    "optimum",
    "unknown",
]


class BaselineAnswer(StrictModel):
    method: Literal["direct_llm", "keyword_rule"]
    answer_status: AnswerStatus
    scientific_question: str
    outcome_kind: OutcomeKind
    values: list[float | int | str]
    unit_or_type: str | None
    basis: str | None
    page: int | None = Field(default=None, ge=1)
    locator: str
    quote: str
    self_reported_confidence: float = Field(ge=0, le=1)
    quote_verified: bool
    quote_verification_note: str
    selected_source_pages: list[int]
    used_for_tuning: bool = False
    formal_accuracy_claim_allowed: bool = False

    @model_validator(mode="after")
    def validate_answer_shape(self) -> "BaselineAnswer":
        if self.answer_status == "abstained":
            if self.values:
                raise ValueError("abstained baseline answer must not have values")
        elif not self.values:
            raise ValueError("answered baseline result must contain a value")
        if self.outcome_kind == "scalar" and len(self.values) != 1:
            raise ValueError("scalar baseline answer requires one value")
        if self.outcome_kind == "range" and len(self.values) != 2:
            raise ValueError("range baseline answer requires two values")
        return self


class RawDirectAnswer(StrictModel):
    answer_status: AnswerStatus
    outcome_kind: OutcomeKind
    values: list[float | int | str]
    unit_or_type: str | None
    basis: str | None
    page: int | None = Field(default=None, ge=1)
    locator: str
    quote: str
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_raw_shape(self) -> "RawDirectAnswer":
        if self.answer_status == "abstained":
            if self.values:
                raise ValueError("abstention must not contain values")
        elif not self.values:
            raise ValueError("non-abstention requires at least one value")
        return self


def direct_answer_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "answer_status": {
                "type": "string",
                "enum": ["answered", "needs_review", "abstained"],
            },
            "outcome_kind": {
                "type": "string",
                "enum": [
                    "scalar",
                    "range",
                    "replicates",
                    "curve",
                    "ranking",
                    "optimum",
                    "unknown",
                ],
            },
            "values": {
                "type": "array",
                "items": {
                    "type": ["number", "integer", "string"],
                },
            },
            "unit_or_type": {"type": ["string", "null"]},
            "basis": {"type": ["string", "null"]},
            "page": {"type": ["integer", "null"]},
            "locator": {"type": "string"},
            "quote": {"type": "string"},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "required": [
            "answer_status",
            "outcome_kind",
            "values",
            "unit_or_type",
            "basis",
            "page",
            "locator",
            "quote",
            "confidence",
        ],
        "additionalProperties": False,
    }


def run_direct_llm_baseline(
    document: DocumentArtifact,
    scientific_question: str,
    *,
    client: LLMClient | Any,
    max_source_chars: int = 50_000,
) -> BaselineAnswer:
    source_text, selected_pages = _select_source_text(
        document,
        max_chars=max_source_chars,
        scientific_question=scientific_question,
    )
    system = (
        "Answer the supplied scientific question from the supplied article. "
        "Return one best explicitly reported answer. Do not calculate, infer, "
        "average, harmonize units, or inspect any external source. If the "
        "answer is not explicit, abstain. A range must contain exactly two "
        "endpoints. Provide one contiguous verbatim supporting quote and its "
        "page number. Do not assess independent reconstructibility, evidence "
        "readiness, system boundaries, or decision robustness."
    )
    user = (
        f"SCIENTIFIC_QUESTION: {scientific_question}\n\n"
        f"ARTICLE:\n{source_text}"
    )
    raw = RawDirectAnswer.model_validate(
        client.chat_json_schema(
            system,
            user,
            direct_answer_schema(),
            schema_name="direct_scientific_answer",
            temperature=0.0,
        )
    )
    verified, note, matched_page = locate_quote(
        document,
        page=raw.page,
        quote=raw.quote,
    )
    return BaselineAnswer(
        method="direct_llm",
        answer_status=raw.answer_status,
        scientific_question=scientific_question,
        outcome_kind=raw.outcome_kind,
        values=raw.values,
        unit_or_type=raw.unit_or_type,
        basis=raw.basis,
        page=matched_page,
        locator=raw.locator,
        quote=raw.quote,
        self_reported_confidence=raw.confidence,
        quote_verified=verified,
        quote_verification_note=note,
        selected_source_pages=selected_pages,
    )


_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_+\-/]{2,}")
_NUMBER = re.compile(
    r"(?<![\w.])(?P<value>[+-]?(?:\d+(?:\.\d+)?|\.\d+))"
    r"(?:\s*(?P<unit>%|wt\.?\s*%|vol\.?\s*%|"
    r"mg\s*g[−–-]?\s*1|mg/g|g\s*L[−–-]?\s*1|g/L|"
    r"mg\s*L[−–-]?\s*1|mg/L|mol\s*L[−–-]?\s*1|mol/L|"
    r"MPa|GPa|kPa|Pa|°C|K|h|min|s|"
    r"kg|mg|g|mL|L|m\^?2|m\^?3))?",
    flags=re.IGNORECASE,
)
_RANGE = re.compile(
    r"(?P<low>[+-]?\d+(?:\.\d+)?)\s*"
    r"(?:[−–—-]|to)\s*"
    r"(?P<high>[+-]?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>%|wt\.?\s*%|vol\.?\s*%|MPa|GPa|kPa|Pa|"
    r"mg/g|g/L|mg/L|mol/L|°C|K|h|min|s)?",
    flags=re.IGNORECASE,
)
_STOPWORDS = {
    "what",
    "which",
    "when",
    "where",
    "were",
    "was",
    "did",
    "does",
    "from",
    "with",
    "within",
    "during",
    "under",
    "into",
    "that",
    "this",
    "reported",
    "obtained",
    "reached",
    "achieve",
    "achieved",
    "maximum",
    "minimum",
    "percentage",
}


def _question_terms(question: str) -> set[str]:
    return {
        token.casefold()
        for token in _WORD.findall(question)
        if token.casefold() not in _STOPWORDS
    }


def _question_numbers(question: str) -> list[float]:
    return [float(match.group("value")) for match in _NUMBER.finditer(question)]


def _sentence_candidates(
    document: DocumentArtifact,
) -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    for page in document.pages:
        normalized = re.sub(r"\s+", " ", page.text).strip()
        for sentence in re.split(
            r"(?<=[.!?;])\s+(?=[A-Z0-9(])|\s{2,}",
            normalized,
        ):
            sentence = sentence.strip()
            if len(sentence) < 20 or not _NUMBER.search(sentence):
                continue
            rows.append((page.page_number, sentence))
    return rows


def _close_to(value: float, other: float) -> bool:
    return math.isclose(
        value,
        other,
        rel_tol=1e-9,
        abs_tol=max(1e-9, abs(other) * 1e-9),
    )


def _pick_numeric_answer(
    sentence: str,
    question: str,
) -> tuple[OutcomeKind, list[float], str | None]:
    question_numbers = _question_numbers(question)
    range_matches = list(_RANGE.finditer(sentence))
    for match in reversed(range_matches):
        values = [float(match.group("low")), float(match.group("high"))]
        if not all(
            any(_close_to(value, qvalue) for qvalue in question_numbers)
            for value in values
        ):
            return "range", values, match.group("unit")

    matches = list(_NUMBER.finditer(sentence))
    candidates: list[tuple[float, re.Match[str]]] = []
    target_terms = _question_terms(question)
    for index, match in enumerate(matches):
        value = float(match.group("value"))
        unit = match.group("unit")
        score = 0.0
        if unit:
            score += 2.0
        if "%" in (unit or "") and any(
            term in question.casefold()
            for term in ("yield", "recovery", "efficiency", "percentage")
        ):
            score += 3.0
        if any(_close_to(value, qvalue) for qvalue in question_numbers):
            score -= 4.0
        window = sentence[
            max(0, match.start() - 90): min(len(sentence), match.end() + 90)
        ].casefold()
        score += sum(term in window for term in target_terms)
        score += index / max(len(matches), 1)
        candidates.append((score, match))
    if not candidates:
        return "unknown", [], None
    _, best = max(candidates, key=lambda item: item[0])
    return (
        "scalar",
        [float(best.group("value"))],
        best.group("unit"),
    )


def run_keyword_rule_baseline(
    document: DocumentArtifact,
    scientific_question: str,
) -> BaselineAnswer:
    terms = _question_terms(scientific_question)
    scored: list[tuple[float, int, str]] = []
    for page, sentence in _sentence_candidates(document):
        sentence_folded = sentence.casefold()
        overlap = sum(term in sentence_folded for term in terms)
        score = float(overlap)
        if overlap:
            score += overlap / max(len(terms), 1)
        if any(
            marker in sentence_folded
            for marker in ("result", "yield", "recovery", "efficiency", "capacity")
        ):
            score += 0.5
        if "references" in sentence_folded[:50]:
            score -= 10.0
        scored.append((score, page, sentence))
    if not scored or max(item[0] for item in scored) <= 0:
        return BaselineAnswer(
            method="keyword_rule",
            answer_status="abstained",
            scientific_question=scientific_question,
            outcome_kind="unknown",
            values=[],
            unit_or_type=None,
            basis=None,
            page=None,
            locator="",
            quote="",
            self_reported_confidence=0.0,
            quote_verified=False,
            quote_verification_note="no question-linked numeric sentence",
            selected_source_pages=[
                page.page_number for page in document.pages
            ],
        )
    score, page, sentence = max(
        scored,
        key=lambda item: (item[0], -item[1]),
    )
    kind, values, unit = _pick_numeric_answer(
        sentence,
        scientific_question,
    )
    if not values:
        return BaselineAnswer(
            method="keyword_rule",
            answer_status="abstained",
            scientific_question=scientific_question,
            outcome_kind="unknown",
            values=[],
            unit_or_type=None,
            basis=None,
            page=None,
            locator="",
            quote="",
            self_reported_confidence=0.0,
            quote_verified=False,
            quote_verification_note="numeric parsing failed",
            selected_source_pages=[
                page.page_number for page in document.pages
            ],
        )
    confidence = min(
        0.95,
        max(0.05, 0.25 + 0.1 * score),
    )
    return BaselineAnswer(
        method="keyword_rule",
        answer_status="answered",
        scientific_question=scientific_question,
        outcome_kind=kind,
        values=values,
        unit_or_type=unit,
        basis=None,
        page=page,
        locator=f"page {page} question-linked numeric sentence",
        quote=sentence,
        self_reported_confidence=confidence,
        quote_verified=True,
        quote_verification_note=(
            "quote selected directly from parsed page text"
        ),
        selected_source_pages=[
            item.page_number for item in document.pages
        ],
    )
