from __future__ import annotations

from collections import defaultdict
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


DecisionType = Literal[
    "top1_choice",
    "ranking",
    "optimum",
    "curve_extremum",
    "hotspot",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DecisionReference(StrictModel):
    item_id: str
    decision_type: DecisionType
    reference_choice: str
    source_evidence_verified: bool = True
    synthetic: bool = False


class DecisionPrediction(StrictModel):
    item_id: str
    method: str
    answer_status: Literal["answered", "abstained", "needs_review"]
    predicted_choice: str | None
    source_quote_verified: bool
    synthetic: bool = False


class SyntheticAccuracyScenario(StrictModel):
    scenario_id: str
    sample_size: int = Field(ge=1)
    error_count: int = Field(ge=0)
    requested_accuracy_label: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )
    artifact_class: Literal["synthetic_only"] = "synthetic_only"
    empirical_status: Literal["not_empirical"] = "not_empirical"
    paper_claim_status: Literal[
        "not_for_paper_claim"
    ] = "not_for_paper_claim"

    @model_validator(mode="after")
    def validate_error_count(self) -> "SyntheticAccuracyScenario":
        if self.error_count > self.sample_size:
            raise ValueError("error_count cannot exceed sample_size")
        return self


def evaluate_decision_predictions(
    references: list[DecisionReference],
    predictions: list[DecisionPrediction],
    *,
    evaluation_id: str,
) -> dict[str, Any]:
    reference_by_id = {item.item_id: item for item in references}
    if len(reference_by_id) != len(references):
        raise ValueError("reference item_id values must be unique")

    grouped: dict[str, list[DecisionPrediction]] = defaultdict(list)
    for prediction in predictions:
        grouped[prediction.method].append(prediction)

    expected_ids = set(reference_by_id)
    methods = []
    detail_rows = []
    issues = []
    for method in sorted(grouped):
        method_predictions = grouped[method]
        predicted_ids = {item.item_id for item in method_predictions}
        if len(predicted_ids) != len(method_predictions):
            issues.append(f"duplicate_prediction_item:{method}")
        if predicted_ids != expected_ids:
            issues.append(f"item_set_mismatch:{method}")

        answered = 0
        correct = 0
        incorrect = 0
        verified_answered = 0
        synthetic_rows = 0
        for prediction in method_predictions:
            reference = reference_by_id.get(prediction.item_id)
            if reference is None:
                continue
            is_answered = prediction.answer_status == "answered"
            is_correct = bool(
                is_answered
                and prediction.predicted_choice
                == reference.reference_choice
            )
            answered += int(is_answered)
            correct += int(is_correct)
            incorrect += int(is_answered and not is_correct)
            verified_answered += int(
                is_answered and prediction.source_quote_verified
            )
            synthetic_rows += int(
                prediction.synthetic or reference.synthetic
            )
            detail_rows.append(
                {
                    "item_id": prediction.item_id,
                    "method": method,
                    "decision_type": reference.decision_type,
                    "reference_choice": reference.reference_choice,
                    "predicted_choice": prediction.predicted_choice,
                    "answer_status": prediction.answer_status,
                    "correct": is_correct,
                    "source_quote_verified": (
                        prediction.source_quote_verified
                    ),
                    "synthetic": (
                        prediction.synthetic or reference.synthetic
                    ),
                }
            )

        total = len(references)
        methods.append(
            {
                "method": method,
                "item_count": total,
                "answered_count": answered,
                "correct_count": correct,
                "incorrect_count": incorrect,
                "abstained_or_review_count": total - answered,
                "accuracy_over_all_items": (
                    correct / total if total else None
                ),
                "accuracy_among_answered": (
                    correct / answered if answered else None
                ),
                "error_acceptance_rate": (
                    incorrect / answered if answered else None
                ),
                "coverage": answered / total if total else None,
                "verified_evidence_rate_among_answered": (
                    verified_answered / answered if answered else None
                ),
                "synthetic_row_count": synthetic_rows,
            }
        )

    synthetic = bool(
        references
        and all(reference.synthetic for reference in references)
        and predictions
        and all(prediction.synthetic for prediction in predictions)
    )
    return {
        "evaluation_id": evaluation_id,
        "artifact_class": (
            "synthetic_only" if synthetic else "empirical_evaluation"
        ),
        "empirical_status": (
            "not_empirical" if synthetic else "empirical"
        ),
        "paper_claim_status": (
            "not_for_paper_claim"
            if synthetic
            else "subject_to_claim_gate"
        ),
        "reference_count": len(references),
        "method_count": len(methods),
        "methods": methods,
        "details": detail_rows,
        "issues": issues,
        "valid": not issues,
    }


def build_synthetic_accuracy_scenario(
    scenario: SyntheticAccuracyScenario,
    *,
    method: str = "agent",
) -> dict[str, Any]:
    references = []
    predictions = []
    first_error_index = scenario.sample_size - scenario.error_count + 1
    for index in range(1, scenario.sample_size + 1):
        item_id = f"synthetic_decision_{index:03d}"
        correct_choice = f"route_{index:03d}_A"
        is_error = index >= first_error_index
        references.append(
            DecisionReference(
                item_id=item_id,
                decision_type="top1_choice",
                reference_choice=correct_choice,
                synthetic=True,
            )
        )
        predictions.append(
            DecisionPrediction(
                item_id=item_id,
                method=method,
                answer_status="answered",
                predicted_choice=(
                    f"route_{index:03d}_B"
                    if is_error
                    else correct_choice
                ),
                source_quote_verified=True,
                synthetic=True,
            )
        )

    evaluation = evaluate_decision_predictions(
        references,
        predictions,
        evaluation_id=scenario.scenario_id,
    )
    method_result = evaluation["methods"][0]
    observed_accuracy = method_result["accuracy_over_all_items"]
    observed_error_rate = method_result["error_acceptance_rate"]
    requested = scenario.requested_accuracy_label
    return {
        **evaluation,
        "scenario": scenario.model_dump(mode="json"),
        "observed_accuracy": observed_accuracy,
        "observed_error_rate": observed_error_rate,
        "requested_accuracy_label": requested,
        "requested_label_matches_observed": (
            requested is None
            or abs(float(requested) - float(observed_accuracy)) < 1e-12
        ),
        "arithmetic_note": (
            f"{scenario.error_count}/{scenario.sample_size} errors means "
            f"{scenario.sample_size - scenario.error_count}/"
            f"{scenario.sample_size} correct = "
            f"{100 * float(observed_accuracy):.2f}% accuracy."
        ),
    }
