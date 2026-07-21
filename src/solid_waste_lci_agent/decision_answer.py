from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .formal_baselines import BaselineAnswer


DecisionType = Literal[
    "top1_choice",
    "ranking",
    "optimum",
    "curve_extremum",
    "hotspot",
]
MethodName = Literal["agent", "direct_llm", "keyword_rule"]
AnswerStatus = Literal["answered", "needs_review", "abstained", "failed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DecisionParameter(StrictModel):
    name: str
    value: float | int | str | bool
    unit: str | None = None


class DecisionMethodAnswer(StrictModel):
    paper_id: str
    method: MethodName
    scientific_question: str
    decision_type: DecisionType
    answer_status: AnswerStatus
    predicted_choice: str | None
    ranking_items: list[str]
    optimum_parameters: list[DecisionParameter]
    outcome_values: list[float | int | str]
    outcome_unit_or_type: str | None
    selected_claim_id: str | None
    page: int | None = Field(default=None, ge=1)
    locator: str
    quote: str
    source_quote_verified: bool
    self_reported_or_deterministic_confidence: float = Field(
        ge=0,
        le=1,
    )
    selection_notes: list[str]
    used_for_tuning: bool = False
    machine_provisional_reference_not_gold: bool = True
    formal_accuracy_claim_allowed: bool = False

    @model_validator(mode="after")
    def validate_answer(self) -> "DecisionMethodAnswer":
        payload_present = bool(
            self.predicted_choice
            or self.ranking_items
            or self.optimum_parameters
            or self.outcome_values
        )
        if self.answer_status == "answered" and not payload_present:
            raise ValueError("answered decision must contain an answer payload")
        if self.answer_status in {"abstained", "failed"} and payload_present:
            raise ValueError(
                "abstained or failed decision must not contain an answer payload"
            )
        return self


def _normalise(text: Any) -> str:
    value = unicodedata.normalize("NFKC", str(text or ""))
    value = value.replace("\u00ad", "")
    value = re.sub(r"[‐‑‒–—−]", "-", value)
    value = re.sub(r"[^0-9a-zA-Z%°+\-/]+", " ", value.casefold())
    return re.sub(r"\s+", " ", value).strip()


def _question_terms(question: str) -> set[str]:
    stop = {
        "which",
        "what",
        "where",
        "when",
        "under",
        "with",
        "from",
        "that",
        "this",
        "were",
        "was",
        "did",
        "the",
        "and",
        "for",
        "reported",
    }
    return {
        token
        for token in _normalise(question).split()
        if len(token) >= 3 and token not in stop
    }


def _component_value(claim: dict[str, Any], name: str) -> str | None:
    component = claim.get(name)
    if not isinstance(component, dict):
        return None
    value = component.get("value")
    if value is None or component.get("status") != "reported":
        return None
    return str(value).strip() or None


def _outcome(claim: dict[str, Any]) -> dict[str, Any]:
    value = claim.get("reported_outcome")
    return value if isinstance(value, dict) else {}


def _claim_search_text(claim: dict[str, Any]) -> str:
    parts = [
        _component_value(claim, "claim_text"),
        _component_value(claim, "material_or_waste_stream"),
        _component_value(claim, "valorization_route"),
        _component_value(claim, "comparator"),
        _outcome(claim).get("basis"),
        _outcome(claim).get("unit_or_type"),
    ]
    parts.extend(
        str(item)
        for item in _outcome(claim).get("values", [])
    )
    return " ".join(str(item) for item in parts if item)


def _claim_score(
    claim: dict[str, Any],
    *,
    question: str,
    decision_type: DecisionType,
) -> tuple[int, int, int, str]:
    outcome = _outcome(claim)
    kind = str(outcome.get("kind") or "")
    expected = {
        "ranking": {"ranking"},
        "optimum": {"optimum"},
        "curve_extremum": {"optimum", "curve", "scalar"},
        "top1_choice": {"ranking", "scalar", "range"},
        "hotspot": {"ranking", "scalar", "range"},
    }[decision_type]
    kind_score = 6 if kind in expected else 0
    overlap = len(
        _question_terms(question)
        & set(_normalise(_claim_search_text(claim)).split())
    )
    verified = int(
        bool(_outcome(claim).get("evidence", {}).get("verified"))
    )
    comparative = int(bool(claim.get("comparative")))
    return (
        kind_score + overlap + 2 * verified + comparative,
        verified,
        overlap,
        str(claim.get("claim_id") or ""),
    )


def _parameters(
    values: list[Any],
) -> list[DecisionParameter]:
    rows = []
    for item in values:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        value = item.get("value")
        if not name or value is None or isinstance(value, (dict, list)):
            continue
        rows.append(
            DecisionParameter(
                name=name,
                value=value,
                unit=(
                    str(item["unit"]).strip()
                    if item.get("unit") is not None
                    else None
                ),
            )
        )
    return rows


def _reported_conditions(
    claim: dict[str, Any],
) -> list[DecisionParameter]:
    rows = []
    for item in claim.get("reported_conditions", []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        value = item.get("value")
        if not name or value is None or isinstance(value, (dict, list)):
            continue
        rows.append(
            DecisionParameter(
                name=name,
                value=value,
                unit=(
                    str(item["unit"]).strip()
                    if item.get("unit") is not None
                    else None
                ),
            )
        )
    return rows


def _parameter_text(parameters: list[DecisionParameter]) -> str | None:
    if not parameters:
        return None
    return "; ".join(
        " ".join(
            item
            for item in (
                parameter.name,
                str(parameter.value),
                parameter.unit,
            )
            if item
        )
        for parameter in parameters
    )


def adapt_agent_decision_answer(
    *,
    paper_id: str,
    scientific_question: str,
    decision_type: DecisionType,
    run_result: dict[str, Any],
    claim_batch: dict[str, Any] | None,
) -> DecisionMethodAnswer:
    run_status = str(run_result.get("status") or "failed")
    claims = (
        claim_batch.get("claims", [])
        if isinstance(claim_batch, dict)
        else []
    )
    if run_status == "failed":
        return DecisionMethodAnswer(
            paper_id=paper_id,
            method="agent",
            scientific_question=scientific_question,
            decision_type=decision_type,
            answer_status="failed",
            predicted_choice=None,
            ranking_items=[],
            optimum_parameters=[],
            outcome_values=[],
            outcome_unit_or_type=None,
            selected_claim_id=None,
            locator="",
            quote="",
            source_quote_verified=False,
            self_reported_or_deterministic_confidence=0.0,
            selection_notes=["claim_agent_failed"],
        )
    if not claims:
        return DecisionMethodAnswer(
            paper_id=paper_id,
            method="agent",
            scientific_question=scientific_question,
            decision_type=decision_type,
            answer_status="abstained",
            predicted_choice=None,
            ranking_items=[],
            optimum_parameters=[],
            outcome_values=[],
            outcome_unit_or_type=None,
            selected_claim_id=None,
            locator="",
            quote="",
            source_quote_verified=False,
            self_reported_or_deterministic_confidence=0.0,
            selection_notes=[
                str(
                    run_result.get("abstention_reason")
                    or "no_claims_available"
                )
            ],
        )

    selected = max(
        claims,
        key=lambda claim: _claim_score(
            claim,
            question=scientific_question,
            decision_type=decision_type,
        ),
    )
    outcome = _outcome(selected)
    evidence = outcome.get("evidence", {})
    kind = str(outcome.get("kind") or "")
    values = list(outcome.get("values") or [])
    ranking_items = [
        str(item).strip()
        for item in values
        if kind == "ranking" and str(item).strip()
    ]
    optimum_parameters = (
        _parameters(values) if kind == "optimum" else []
    )
    if decision_type == "curve_extremum" and not optimum_parameters:
        optimum_parameters = _reported_conditions(selected)

    predicted_choice: str | None
    if decision_type == "ranking":
        predicted_choice = ranking_items[0] if ranking_items else None
    elif decision_type in {"optimum", "curve_extremum"}:
        predicted_choice = _parameter_text(optimum_parameters)
        if not predicted_choice:
            predicted_choice = _component_value(selected, "claim_text")
    elif ranking_items:
        predicted_choice = ranking_items[0]
    else:
        predicted_choice = _component_value(selected, "claim_text")
        if not predicted_choice:
            predicted_choice = (
                _component_value(selected, "valorization_route")
                or _component_value(selected, "material_or_waste_stream")
                or _component_value(selected, "comparator")
            )

    quote_verified = bool(evidence.get("verified"))
    payload_present = bool(
        predicted_choice or ranking_items or optimum_parameters or values
    )
    if not payload_present:
        answer_status: AnswerStatus = "abstained"
    elif run_status == "completed" and quote_verified:
        answer_status = "answered"
    else:
        answer_status = "needs_review"

    score = _claim_score(
        selected,
        question=scientific_question,
        decision_type=decision_type,
    )
    confidence = min(
        0.95,
        0.45
        + 0.20 * int(quote_verified)
        + 0.15 * int(score[1] > 0)
        + 0.02 * min(score[2], 5),
    )
    return DecisionMethodAnswer(
        paper_id=paper_id,
        method="agent",
        scientific_question=scientific_question,
        decision_type=decision_type,
        answer_status=answer_status,
        predicted_choice=predicted_choice,
        ranking_items=ranking_items,
        optimum_parameters=optimum_parameters,
        outcome_values=[
            item
            for item in values
            if isinstance(item, (float, int, str))
        ],
        outcome_unit_or_type=(
            str(outcome["unit_or_type"])
            if outcome.get("unit_or_type") is not None
            else None
        ),
        selected_claim_id=str(selected.get("claim_id") or "") or None,
        page=evidence.get("page"),
        locator=str(evidence.get("locator") or ""),
        quote=str(evidence.get("quote") or ""),
        source_quote_verified=quote_verified,
        self_reported_or_deterministic_confidence=confidence,
        selection_notes=[
            "deterministic question-token and outcome-kind claim selection",
            f"selected_outcome_kind:{kind or 'unknown'}",
            f"claim_agent_run_status:{run_status}",
        ],
    )


def adapt_baseline_decision_answer(
    *,
    paper_id: str,
    decision_type: DecisionType,
    baseline: BaselineAnswer | dict[str, Any],
) -> DecisionMethodAnswer:
    if not isinstance(baseline, BaselineAnswer):
        baseline = BaselineAnswer.model_validate(baseline)
    values = list(baseline.values)
    answer_status: AnswerStatus = baseline.answer_status
    if answer_status == "abstained":
        predicted_choice = None
        ranking_items: list[str] = []
        optimum_parameters: list[DecisionParameter] = []
        output_values: list[float | int | str] = []
    else:
        output_values = list(values)
        ranking_items = (
            [str(item).strip() for item in values if str(item).strip()]
            if baseline.outcome_kind == "ranking"
            else []
        )
        optimum_parameters = []
        if baseline.outcome_kind == "optimum":
            optimum_parameters = [
                DecisionParameter(
                    name="reported optimum",
                    value=item,
                    unit=baseline.unit_or_type,
                )
                for item in values
            ]
        predicted_choice = (
            ranking_items[0]
            if ranking_items
            else " ".join(str(item) for item in values).strip() or None
        )
        if predicted_choice and baseline.unit_or_type:
            unit = str(baseline.unit_or_type).strip()
            if unit and unit not in predicted_choice:
                predicted_choice = f"{predicted_choice} {unit}"
    return DecisionMethodAnswer(
        paper_id=paper_id,
        method=baseline.method,
        scientific_question=baseline.scientific_question,
        decision_type=decision_type,
        answer_status=answer_status,
        predicted_choice=predicted_choice,
        ranking_items=ranking_items,
        optimum_parameters=optimum_parameters,
        outcome_values=output_values,
        outcome_unit_or_type=baseline.unit_or_type,
        selected_claim_id=None,
        page=baseline.page,
        locator=baseline.locator,
        quote=baseline.quote,
        source_quote_verified=baseline.quote_verified,
        self_reported_or_deterministic_confidence=(
            baseline.self_reported_confidence
        ),
        selection_notes=[
            f"adapted_from_existing_{baseline.method}_baseline",
            f"baseline_outcome_kind:{baseline.outcome_kind}",
        ],
    )


def _text_match(reference: str, prediction: str | None) -> bool:
    left = _normalise(reference)
    right = _normalise(prediction)
    return bool(left and right and (left == right or left in right))


def score_machine_provisional_anchor(
    *,
    reference: dict[str, Any],
    answer: DecisionMethodAnswer | dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(answer, DecisionMethodAnswer):
        answer = DecisionMethodAnswer.model_validate(answer)
    decision_type = str(reference["decision_type"])
    answered = answer.answer_status == "answered"
    reference_choice = str(reference.get("reference_choice") or "")
    agreement = False
    agreement_components: dict[str, Any] = {}

    if answered and decision_type == "ranking":
        expected = [
            _normalise(item)
            for item in reference.get("reference_ranking", [])
        ]
        predicted = [_normalise(item) for item in answer.ranking_items]
        agreement = bool(expected and predicted == expected)
        agreement_components = {
            "reference_ranking": expected,
            "predicted_ranking": predicted,
            "top_choice_match": bool(
                expected and predicted and expected[0] == predicted[0]
            ),
        }
    elif answered and decision_type in {"optimum", "curve_extremum"}:
        parameter_text = _parameter_text(answer.optimum_parameters)
        candidate = " ".join(
            item
            for item in (
                answer.predicted_choice,
                parameter_text,
                " ".join(str(item) for item in answer.outcome_values),
            )
            if item
        )
        agreement = _text_match(reference_choice, candidate)
        expected_parameters = reference.get(
            "reference_optimum_parameters",
            [],
        )
        parameter_hits = []
        for item in expected_parameters:
            expected_value = " ".join(
                str(value)
                for value in (
                    item.get("value"),
                    item.get("unit"),
                )
                if value is not None
            )
            parameter_hits.append(
                {
                    "name": item.get("name"),
                    "value_match": _text_match(
                        expected_value,
                        candidate,
                    ),
                }
            )
        if expected_parameters:
            agreement = agreement or all(
                item["value_match"] for item in parameter_hits
            )
        agreement_components = {
            "reference_choice_match": _text_match(
                reference_choice,
                candidate,
            ),
            "reference_parameter_matches": parameter_hits,
        }
    elif answered:
        agreement = _text_match(
            reference_choice,
            answer.predicted_choice,
        )
        agreement_components = {
            "reference_choice_match": agreement,
        }

    return {
        "paper_id": answer.paper_id,
        "method": answer.method,
        "decision_type": decision_type,
        "answer_status": answer.answer_status,
        "answered": answered,
        "machine_provisional_anchor_agreement": agreement,
        "source_quote_verified": answer.source_quote_verified,
        "confidence": (
            answer.self_reported_or_deterministic_confidence
        ),
        "agreement_components": agreement_components,
        "reference_class": "machine_provisional_not_gold",
        "formal_accuracy_claim_allowed": False,
    }
