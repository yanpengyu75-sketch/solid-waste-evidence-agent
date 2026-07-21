from __future__ import annotations

import math
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict
from scipy.stats import kendalltau

from .evidence_readiness import (
    ClaimReadinessInput,
    ReadinessState,
    ReportedOutcome,
    assess_claim_readiness,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OutcomeAnchorScore(StrictModel):
    outcome_kind: str
    comparable: bool
    within_tolerance: bool | None
    metrics: dict[str, Any]
    issues: list[str]


class PerturbationCaseResult(StrictModel):
    perturbation_id: str
    expected_state: ReadinessState
    observed_state: ReadinessState
    passed: bool


class PerturbationSuiteResult(StrictModel):
    claim_id: str
    base_state: ReadinessState
    cases: list[PerturbationCaseResult]
    passed_cases: int
    total_cases: int
    all_passed: bool


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    return None


def _tolerance_pass(
    predicted: float,
    reference: float,
    *,
    absolute_tolerance: float,
    relative_tolerance: float,
) -> bool:
    allowed = max(
        absolute_tolerance,
        relative_tolerance * abs(reference),
    )
    return abs(predicted - reference) <= allowed


def _relative_error(predicted: float, reference: float) -> float | None:
    if reference == 0:
        return None
    return abs(predicted - reference) / abs(reference)


def _curve_points(values: list[Any]) -> tuple[np.ndarray, np.ndarray] | None:
    points: list[tuple[float, float]] = []
    for item in values:
        if isinstance(item, dict):
            x = _number(item.get("x"))
            y = _number(item.get("y"))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            x = _number(item[0])
            y = _number(item[1])
        else:
            return None
        if x is None or y is None:
            return None
        points.append((x, y))
    if len(points) < 2:
        return None
    points.sort()
    x_values = np.asarray([item[0] for item in points], dtype=float)
    y_values = np.asarray([item[1] for item in points], dtype=float)
    if len(np.unique(x_values)) != len(x_values):
        return None
    return x_values, y_values


def _ranking_items(values: list[Any]) -> list[str] | None:
    items: list[str] = []
    for value in values:
        if isinstance(value, str):
            item = value.strip()
        elif isinstance(value, dict) and value.get("item") is not None:
            item = str(value["item"]).strip()
        else:
            return None
        if not item or item in items:
            return None
        items.append(item)
    return items or None


def score_outcome_against_anchor(
    prediction: ReportedOutcome,
    reference: ReportedOutcome,
    *,
    absolute_tolerance: float = 1e-6,
    relative_tolerance: float = 0.05,
) -> OutcomeAnchorScore:
    issues: list[str] = []
    if not prediction.evidence.verified:
        issues.append("prediction_evidence_not_verified")
    if not reference.evidence.verified:
        issues.append("reference_evidence_not_verified")
    if prediction.kind != reference.kind:
        issues.append("outcome_kind_mismatch")
    if prediction.unit_or_type != reference.unit_or_type:
        issues.append("unit_or_type_mismatch")
    if prediction.basis != reference.basis:
        issues.append("reference_basis_mismatch")
    if issues:
        return OutcomeAnchorScore(
            outcome_kind=reference.kind,
            comparable=False,
            within_tolerance=None,
            metrics={},
            issues=issues,
        )

    if reference.kind == "scalar":
        predicted = _number(prediction.values[0])
        expected = _number(reference.values[0])
        if predicted is None or expected is None:
            exact = prediction.values[0] == reference.values[0]
            return OutcomeAnchorScore(
                outcome_kind="scalar",
                comparable=True,
                within_tolerance=exact,
                metrics={"exact_match": exact},
                issues=[],
            )
        absolute_error = abs(predicted - expected)
        return OutcomeAnchorScore(
            outcome_kind="scalar",
            comparable=True,
            within_tolerance=_tolerance_pass(
                predicted,
                expected,
                absolute_tolerance=absolute_tolerance,
                relative_tolerance=relative_tolerance,
            ),
            metrics={
                "absolute_error": absolute_error,
                "relative_error": _relative_error(predicted, expected),
            },
            issues=[],
        )

    if reference.kind == "range":
        predicted = [_number(value) for value in prediction.values]
        expected = [_number(value) for value in reference.values]
        if any(value is None for value in predicted + expected):
            return OutcomeAnchorScore(
                outcome_kind="range",
                comparable=False,
                within_tolerance=None,
                metrics={},
                issues=["range_values_not_numeric"],
            )
        pred_low, pred_high = sorted(predicted)  # type: ignore[arg-type]
        ref_low, ref_high = sorted(expected)  # type: ignore[arg-type]
        intersection = max(
            0.0,
            min(pred_high, ref_high) - max(pred_low, ref_low),
        )
        union = max(pred_high, ref_high) - min(pred_low, ref_low)
        interval_iou = intersection / union if union else 1.0
        lower_pass = _tolerance_pass(
            pred_low,
            ref_low,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        upper_pass = _tolerance_pass(
            pred_high,
            ref_high,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        return OutcomeAnchorScore(
            outcome_kind="range",
            comparable=True,
            within_tolerance=lower_pass and upper_pass,
            metrics={
                "lower_bound_error": abs(pred_low - ref_low),
                "upper_bound_error": abs(pred_high - ref_high),
                "interval_intersection_over_union": interval_iou,
            },
            issues=[],
        )

    if reference.kind == "replicates":
        predicted = [_number(value) for value in prediction.values]
        expected = [_number(value) for value in reference.values]
        if any(value is None for value in predicted + expected):
            return OutcomeAnchorScore(
                outcome_kind="replicates",
                comparable=False,
                within_tolerance=None,
                metrics={},
                issues=["replicate_values_not_numeric"],
            )
        pred_array = np.sort(np.asarray(predicted, dtype=float))
        ref_array = np.sort(np.asarray(expected, dtype=float))
        count_match = len(pred_array) == len(ref_array)
        sorted_mae = (
            float(np.mean(np.abs(pred_array - ref_array)))
            if count_match
            else None
        )
        value_pass = bool(
            count_match
            and all(
                _tolerance_pass(
                    float(pred),
                    float(ref),
                    absolute_tolerance=absolute_tolerance,
                    relative_tolerance=relative_tolerance,
                )
                for pred, ref in zip(pred_array, ref_array, strict=True)
            )
        )
        return OutcomeAnchorScore(
            outcome_kind="replicates",
            comparable=True,
            within_tolerance=value_pass,
            metrics={
                "replicate_count_match": count_match,
                "order_invariant_value_mae": sorted_mae,
                "mean_error": abs(
                    float(np.mean(pred_array))
                    - float(np.mean(ref_array))
                ),
                "standard_deviation_error": abs(
                    float(np.std(pred_array, ddof=1))
                    - float(np.std(ref_array, ddof=1))
                ),
            },
            issues=[],
        )

    if reference.kind == "curve":
        predicted = _curve_points(prediction.values)
        expected = _curve_points(reference.values)
        if predicted is None or expected is None:
            return OutcomeAnchorScore(
                outcome_kind="curve",
                comparable=False,
                within_tolerance=None,
                metrics={},
                issues=["curve_points_invalid"],
            )
        pred_x, pred_y = predicted
        ref_x, ref_y = expected
        overlap_low = max(float(pred_x.min()), float(ref_x.min()))
        overlap_high = min(float(pred_x.max()), float(ref_x.max()))
        overlap_mask = (ref_x >= overlap_low) & (ref_x <= overlap_high)
        overlap_x = ref_x[overlap_mask]
        overlap_ref_y = ref_y[overlap_mask]
        if len(overlap_x) < 2:
            return OutcomeAnchorScore(
                outcome_kind="curve",
                comparable=False,
                within_tolerance=None,
                metrics={
                    "overlap_domain_point_count": int(len(overlap_x))
                },
                issues=["curve_overlap_insufficient"],
            )
        interpolated = np.interp(overlap_x, pred_x, pred_y)
        errors = interpolated - overlap_ref_y
        rmse = float(np.sqrt(np.mean(errors**2)))
        correlation = (
            float(np.corrcoef(interpolated, overlap_ref_y)[0, 1])
            if np.std(interpolated) > 0
            and np.std(overlap_ref_y) > 0
            else None
        )
        scale = max(float(np.max(np.abs(overlap_ref_y))), 1e-12)
        return OutcomeAnchorScore(
            outcome_kind="curve",
            comparable=True,
            within_tolerance=rmse <= max(
                absolute_tolerance,
                relative_tolerance * scale,
            ),
            metrics={
                "overlap_domain_point_count": int(len(overlap_x)),
                "interpolated_rmse": rmse,
                "correlation": correlation,
            },
            issues=[],
        )

    if reference.kind == "ranking":
        predicted = _ranking_items(prediction.values)
        expected = _ranking_items(reference.values)
        if predicted is None or expected is None:
            return OutcomeAnchorScore(
                outcome_kind="ranking",
                comparable=False,
                within_tolerance=None,
                metrics={},
                issues=["ranking_items_invalid"],
            )
        common = [item for item in expected if item in predicted]
        overlap = len(common) / len(set(expected) | set(predicted))
        tau = None
        if len(common) >= 2:
            reference_ranks = list(range(len(common)))
            prediction_ranks = [predicted.index(item) for item in common]
            tau_result = kendalltau(reference_ranks, prediction_ranks)
            tau = (
                float(tau_result.statistic)
                if tau_result.statistic is not None
                else None
            )
        top_match = predicted[0] == expected[0]
        return OutcomeAnchorScore(
            outcome_kind="ranking",
            comparable=True,
            within_tolerance=(
                set(predicted) == set(expected)
                and predicted == expected
            ),
            metrics={
                "top_choice_match": top_match,
                "item_overlap": overlap,
                "kendall_tau_on_common_items": tau,
            },
            issues=[],
        )

    predicted_items = {
        str(item.get("name")): item
        for item in prediction.values
        if isinstance(item, dict) and item.get("name") is not None
    }
    reference_items = {
        str(item.get("name")): item
        for item in reference.values
        if isinstance(item, dict) and item.get("name") is not None
    }
    if not predicted_items or not reference_items:
        return OutcomeAnchorScore(
            outcome_kind="optimum",
            comparable=False,
            within_tolerance=None,
            metrics={},
            issues=["optimum_parameters_invalid"],
        )
    common_names = sorted(set(predicted_items) & set(reference_items))
    parameter_results: dict[str, Any] = {}
    all_within = set(predicted_items) == set(reference_items)
    for name in common_names:
        predicted_item = predicted_items[name]
        reference_item = reference_items[name]
        predicted_unit = predicted_item.get("unit")
        reference_unit = reference_item.get("unit")
        if predicted_unit != reference_unit:
            parameter_results[name] = {
                "unit_match": False,
                "within_tolerance": False,
            }
            all_within = False
            continue
        predicted_value = _number(predicted_item.get("value"))
        reference_value = _number(reference_item.get("value"))
        if predicted_value is None or reference_value is None:
            match = (
                predicted_item.get("value")
                == reference_item.get("value")
            )
            parameter_results[name] = {
                "unit_match": True,
                "exact_match": match,
                "within_tolerance": match,
            }
            all_within = all_within and match
            continue
        passed = _tolerance_pass(
            predicted_value,
            reference_value,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        parameter_results[name] = {
            "unit_match": True,
            "absolute_error": abs(
                predicted_value - reference_value
            ),
            "relative_error": _relative_error(
                predicted_value,
                reference_value,
            ),
            "within_tolerance": passed,
        }
        all_within = all_within and passed
    return OutcomeAnchorScore(
        outcome_kind="optimum",
        comparable=bool(common_names),
        within_tolerance=all_within,
        metrics={
            "variable_match": set(predicted_items)
            == set(reference_items),
            "parameter_results": parameter_results,
            "all_parameters_within_tolerance": all_within,
        },
        issues=[],
    )


def run_readiness_perturbation_suite(
    claim: ClaimReadinessInput,
) -> PerturbationSuiteResult:
    base = assess_claim_readiness(claim)
    if not base.accepted_for_reconstruction:
        raise ValueError(
            "base claim must pass the reconstruction gate before "
            "controlled perturbation testing"
        )

    cases: list[tuple[str, ClaimReadinessInput, ReadinessState]] = []

    unverified = claim.model_copy(deep=True)
    assert unverified.reported_outcome is not None
    unverified.reported_outcome.evidence.verified = False
    cases.append(
        (
            "unverify_outcome_evidence",
            unverified,
            "not_quantitatively_assessable",
        )
    )

    missing_basis = claim.model_copy(deep=True)
    assert missing_basis.reported_outcome is not None
    missing_basis.reported_outcome.basis = None
    cases.append(
        (
            "remove_reference_basis",
            missing_basis,
            "reported_but_not_reconstructible",
        )
    )

    missing_conditions = claim.model_copy(deep=True)
    missing_conditions.conditions_status = "not_reported"
    missing_conditions.reported_conditions = []
    cases.append(
        (
            "remove_required_conditions",
            missing_conditions,
            "reported_but_not_reconstructible",
        )
    )

    conflict = claim.model_copy(deep=True)
    conflict.unresolved_conflicts.append("controlled_conflict")
    cases.append(
        (
            "introduce_source_conflict",
            conflict,
            "reported_but_not_reconstructible",
        )
    )

    if claim.comparative:
        missing_comparator = claim.model_copy(deep=True)
        if missing_comparator.comparator is not None:
            missing_comparator.comparator.evidence.verified = False
        cases.append(
            (
                "remove_comparator",
                missing_comparator,
                "reconstructible",
            )
        )

    results: list[PerturbationCaseResult] = []
    for perturbation_id, perturbed_claim, expected_state in cases:
        observed = assess_claim_readiness(perturbed_claim).readiness_state
        results.append(
            PerturbationCaseResult(
                perturbation_id=perturbation_id,
                expected_state=expected_state,
                observed_state=observed,
                passed=observed == expected_state,
            )
        )

    passed = sum(int(item.passed) for item in results)
    return PerturbationSuiteResult(
        claim_id=claim.claim_id,
        base_state=base.readiness_state,
        cases=results,
        passed_cases=passed,
        total_cases=len(results),
        all_passed=passed == len(results),
    )
