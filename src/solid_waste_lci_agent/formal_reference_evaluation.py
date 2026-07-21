from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .evidence_readiness import ClaimReadinessInput, ReadinessState
from .formal_baselines import BaselineAnswer
from .selective_validation import (
    SelectiveValidationRow,
    evaluate_selective_validation,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpertReference(StrictModel):
    paper_id: str
    scientific_question: str
    answerability: str
    outcome_kind: str
    values: list[Any]
    unit_or_type: str | None
    basis: str | None
    page: int | None = Field(default=None, ge=1)
    quote: str
    reconstruction_state: ReadinessState | str
    annotator_confidence: str


class MethodAnswer(StrictModel):
    paper_id: str
    method: str
    answer_status: str
    predicted_state: ReadinessState
    selection_score: float = Field(ge=0, le=1)
    outcome_kind: str | None
    values: list[Any]
    unit_or_type: str | None
    basis: str | None
    page: int | None
    quote: str
    quote_verified: bool
    selection_ambiguous: bool = False


def _norm(text: str | None) -> str:
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.replace("−", "-").replace("–", "-")
    return re.sub(r"\s+", " ", text).strip().casefold()


def _terms(text: str) -> set[str]:
    stop = {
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
    }
    return {
        token.casefold()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9_+\-/]{2,}", text)
        if token.casefold() not in stop
    }


def select_agent_claim(
    paper_id: str,
    question: str,
    claims: list[ClaimReadinessInput],
    readiness_by_claim: dict[str, dict[str, Any]],
) -> MethodAnswer:
    if not claims:
        return MethodAnswer(
            paper_id=paper_id,
            method="agent",
            answer_status="abstained",
            predicted_state="not_quantitatively_assessable",
            selection_score=0.0,
            outcome_kind=None,
            values=[],
            unit_or_type=None,
            basis=None,
            page=None,
            quote="",
            quote_verified=False,
        )
    question_terms = _terms(question)
    scored: list[tuple[float, int, ClaimReadinessInput]] = []
    for index, claim in enumerate(claims):
        outcome = claim.reported_outcome
        text = " ".join(
            [
                claim.claim_text.value or "",
                claim.material_or_waste_stream.value or "",
                claim.valorization_route.value or "",
                outcome.evidence.quote if outcome else "",
            ]
        ).casefold()
        overlap = sum(term in text for term in question_terms)
        score = overlap / max(len(question_terms), 1)
        if outcome is not None and outcome.evidence.verified:
            score += 0.1
        scored.append((score, -index, claim))
    scored.sort(reverse=True, key=lambda item: (item[0], item[1]))
    best_score, _, best = scored[0]
    ambiguous = bool(
        len(scored) > 1
        and math.isclose(scored[1][0], best_score, abs_tol=1e-12)
    )
    readiness = readiness_by_claim.get(best.claim_id, {})
    outcome = best.reported_outcome
    return MethodAnswer(
        paper_id=paper_id,
        method="agent",
        answer_status=(
            "answered" if outcome is not None else "abstained"
        ),
        predicted_state=readiness.get(
            "readiness_state",
            "not_quantitatively_assessable",
        ),
        selection_score=min(1.0, max(0.0, best_score)),
        outcome_kind=outcome.kind if outcome else None,
        values=outcome.values if outcome else [],
        unit_or_type=outcome.unit_or_type if outcome else None,
        basis=outcome.basis if outcome else None,
        page=outcome.evidence.page if outcome else None,
        quote=outcome.evidence.quote if outcome else "",
        quote_verified=bool(
            outcome is not None and outcome.evidence.verified
        ),
        selection_ambiguous=ambiguous,
    )


def baseline_method_answer(
    paper_id: str,
    answer: BaselineAnswer,
    acceptance_mapping: dict[str, ReadinessState],
) -> MethodAnswer:
    return MethodAnswer(
        paper_id=paper_id,
        method=answer.method,
        answer_status=answer.answer_status,
        predicted_state=acceptance_mapping[answer.answer_status],
        selection_score=answer.self_reported_confidence,
        outcome_kind=answer.outcome_kind,
        values=answer.values,
        unit_or_type=answer.unit_or_type,
        basis=answer.basis,
        page=answer.page,
        quote=answer.quote,
        quote_verified=answer.quote_verified,
    )


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def values_match(
    predicted: list[Any],
    reference: list[Any],
    *,
    relative_tolerance: float,
    absolute_tolerance: float = 1e-6,
) -> bool:
    if len(predicted) != len(reference) or not reference:
        return False
    predicted_numbers = [_as_number(value) for value in predicted]
    reference_numbers = [_as_number(value) for value in reference]
    if all(value is not None for value in predicted_numbers + reference_numbers):
        pred = sorted(float(value) for value in predicted_numbers)
        ref = sorted(float(value) for value in reference_numbers)
        return all(
            abs(pvalue - rvalue)
            <= max(absolute_tolerance, relative_tolerance * abs(rvalue))
            for pvalue, rvalue in zip(pred, ref, strict=True)
        )
    return [_norm(str(value)) for value in predicted] == [
        _norm(str(value)) for value in reference
    ]


def evaluate_formal_methods(
    references: list[ExpertReference],
    method_answers: list[MethodAnswer],
    *,
    primary_relative_tolerance: float,
    sensitivity_relative_tolerance: float,
    evaluation_id: str,
) -> dict[str, Any]:
    reference_by_id = {item.paper_id: item for item in references}
    grouped: dict[str, list[MethodAnswer]] = defaultdict(list)
    for answer in method_answers:
        grouped[answer.method].append(answer)
    expected_ids = set(reference_by_id)
    issues: list[str] = []
    detail_rows: list[dict[str, Any]] = []
    method_summaries: list[dict[str, Any]] = []
    selective_rows: list[SelectiveValidationRow] = []

    for method in sorted(grouped):
        answers = grouped[method]
        ids = {item.paper_id for item in answers}
        if ids != expected_ids:
            issues.append(f"item_set_mismatch:{method}")
        answered = 0
        evaluable_answered = 0
        correct_primary = 0
        correct_sensitivity = 0
        explicit_reference_count = 0
        unsafe_answers = 0
        kind_correct = 0
        unit_correct = 0
        page_agreement = 0
        quote_verified = 0
        ambiguous_count = 0
        uncertain_reference_count = 0
        for answer in answers:
            reference = reference_by_id[answer.paper_id]
            explicit = reference.answerability == "explicit_answer"
            not_answerable = (
                reference.answerability == "not_answerable"
            )
            definitive_answerability = explicit or not_answerable
            predicted_answered = answer.answer_status == "answered"
            if explicit:
                explicit_reference_count += 1
            if not definitive_answerability:
                uncertain_reference_count += 1
            if predicted_answered:
                answered += 1
                evaluable_answered += int(definitive_answerability)
            primary_match = bool(
                explicit
                and predicted_answered
                and values_match(
                    answer.values,
                    reference.values,
                    relative_tolerance=primary_relative_tolerance,
                )
            )
            sensitivity_match = bool(
                explicit
                and predicted_answered
                and values_match(
                    answer.values,
                    reference.values,
                    relative_tolerance=sensitivity_relative_tolerance,
                )
            )
            kind_match = bool(
                explicit
                and predicted_answered
                and _norm(answer.outcome_kind)
                == _norm(reference.outcome_kind)
            )
            unit_match = bool(
                explicit
                and predicted_answered
                and _norm(answer.unit_or_type)
                == _norm(reference.unit_or_type)
            )
            page_match = bool(
                explicit
                and predicted_answered
                and reference.page is not None
                and answer.page == reference.page
            )
            unsafe = bool(
                predicted_answered
                and (
                    not_answerable
                    or not primary_match
                    or not answer.quote_verified
                )
                and definitive_answerability
            )
            correct_primary += int(primary_match)
            correct_sensitivity += int(sensitivity_match)
            kind_correct += int(kind_match)
            unit_correct += int(unit_match)
            page_agreement += int(page_match)
            quote_verified += int(
                predicted_answered and answer.quote_verified
            )
            unsafe_answers += int(unsafe)
            ambiguous_count += int(answer.selection_ambiguous)
            detail_rows.append(
                {
                    "paper_id": answer.paper_id,
                    "method": method,
                    "reference_answerability": reference.answerability,
                    "predicted_answer_status": answer.answer_status,
                    "primary_value_match": primary_match,
                    "sensitivity_value_match": sensitivity_match,
                    "outcome_kind_match": kind_match,
                    "unit_match": unit_match,
                    "reference_page_agreement": page_match,
                    "source_quote_verified": answer.quote_verified,
                    "unsafe_answer": unsafe,
                    "selection_ambiguous": answer.selection_ambiguous,
                }
            )
            if reference.reconstruction_state != "uncertain":
                selective_rows.append(
                    SelectiveValidationRow(
                        item_id=answer.paper_id,
                        method=method,
                        predicted_state=answer.predicted_state,
                        reference_state=reference.reconstruction_state,
                        selection_score=answer.selection_score,
                        evidence_location_correct=(
                            page_match
                            if explicit and reference.page
                            else None
                        ),
                    )
                )
        method_summaries.append(
            {
                "method": method,
                "item_count": len(answers),
                "answered_count": answered,
                "evaluable_answered_count": evaluable_answered,
                "answer_coverage": (
                    answered / len(answers) if answers else None
                ),
                "explicit_reference_count": explicit_reference_count,
                "primary_value_correct_count": correct_primary,
                "primary_value_accuracy_on_explicit_references": (
                    correct_primary / explicit_reference_count
                    if explicit_reference_count
                    else None
                ),
                "precision_among_answered": (
                    correct_primary / evaluable_answered
                    if evaluable_answered
                    else None
                ),
                "sensitivity_value_correct_count": correct_sensitivity,
                "outcome_kind_correct_count": kind_correct,
                "unit_correct_count": unit_correct,
                "reference_page_agreement_count": page_agreement,
                "source_quote_verified_answer_count": quote_verified,
                "unsafe_answer_count": unsafe_answers,
                "unsafe_answer_fraction": (
                    unsafe_answers / answered if answered else None
                ),
                "selection_ambiguous_count": ambiguous_count,
                "uncertain_reference_count": uncertain_reference_count,
            }
        )
    selective = (
        evaluate_selective_validation(
            selective_rows,
            evaluation_id=f"{evaluation_id}_selective_readiness",
        ).model_dump(mode="json")
        if selective_rows
        else {
            "evaluation_id": f"{evaluation_id}_selective_readiness",
            "status": "not_estimable_no_definitive_reference",
            "methods": [],
            "issues": ["all_reference_readiness_states_uncertain"],
        }
    )
    return {
        "evaluation_id": evaluation_id,
        "status": "complete" if not issues else "needs_review",
        "reference_count": len(references),
        "methods": method_summaries,
        "selective_readiness": selective,
        "details": detail_rows,
        "issues": issues,
        "claim_boundary": (
            "The primary value metric evaluates one frozen scientific "
            "question per paper. Selective readiness evaluates whether each "
            "method accepted a claim that the blinded expert judged reusable; "
            "it does not establish universal process-model performance."
        ),
    }
