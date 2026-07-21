from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any, Iterable


def wilson_interval(
    successes: int,
    trials: int,
    *,
    confidence_level: float = 0.95,
) -> tuple[float, float]:
    if trials <= 0:
        raise ValueError("trials must be positive")
    if not 0 <= successes <= trials:
        raise ValueError("successes must be between zero and trials")
    if not 0 < confidence_level < 1:
        raise ValueError("confidence_level must be between zero and one")
    z = NormalDist().inv_cdf(0.5 + confidence_level / 2)
    proportion = successes / trials
    denominator = 1 + z**2 / trials
    centre = (proportion + z**2 / (2 * trials)) / denominator
    radius = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / trials
            + z**2 / (4 * trials**2)
        )
        / denominator
    )
    return max(0.0, centre - radius), min(1.0, centre + radius)


def minimum_independent_units(
    expected_proportion: float,
    target_half_width: float,
    *,
    confidence_level: float = 0.95,
    maximum: int = 1_000_000,
) -> int:
    if not 0 <= expected_proportion <= 1:
        raise ValueError("expected_proportion must be between zero and one")
    if not 0 < target_half_width < 1:
        raise ValueError("target_half_width must be between zero and one")
    for trials in range(2, maximum + 1):
        successes = round(expected_proportion * trials)
        lower, upper = wilson_interval(
            successes,
            trials,
            confidence_level=confidence_level,
        )
        if max(expected_proportion - lower, upper - expected_proportion) <= (
            target_half_width
        ):
            return trials
    raise ValueError("required sample exceeds maximum search limit")


def clustered_paper_requirement(
    independent_fields: int,
    *,
    mean_fields_per_paper: float,
    within_paper_icc: float,
) -> dict[str, float | int]:
    if independent_fields <= 0:
        raise ValueError("independent_fields must be positive")
    if mean_fields_per_paper <= 0:
        raise ValueError("mean_fields_per_paper must be positive")
    if not 0 <= within_paper_icc < 1:
        raise ValueError("within_paper_icc must be in [0, 1)")
    design_effect = 1 + (mean_fields_per_paper - 1) * within_paper_icc
    raw_fields = math.ceil(independent_fields * design_effect)
    papers = math.ceil(raw_fields / mean_fields_per_paper)
    return {
        "design_effect": float(design_effect),
        "required_raw_fields": raw_fields,
        "required_papers": papers,
    }


def build_precision_scenarios(config: dict[str, Any]) -> list[dict[str, Any]]:
    confidence = float(config["confidence_level"])
    scenario = config["gold_precision_scenarios"]
    rows = []
    for expected in scenario["expected_field_accuracy"]:
        for half_width in scenario["target_ci_half_width"]:
            independent = minimum_independent_units(
                float(expected),
                float(half_width),
                confidence_level=confidence,
            )
            for fields_per_paper in scenario[
                "mean_scored_fields_per_paper"
            ]:
                for icc in scenario["within_paper_icc"]:
                    clustered = clustered_paper_requirement(
                        independent,
                        mean_fields_per_paper=float(fields_per_paper),
                        within_paper_icc=float(icc),
                    )
                    rows.append(
                        {
                            "expected_field_accuracy": float(expected),
                            "target_ci_half_width": float(half_width),
                            "confidence_level": confidence,
                            "independent_field_equivalents": independent,
                            "mean_scored_fields_per_paper": float(
                                fields_per_paper
                            ),
                            "within_paper_icc": float(icc),
                            **clustered,
                        }
                    )
    return rows


def build_screening_yield_scenarios(
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    reference_size = int(config["screening_reference_size"])
    candidate_pool = int(config["candidate_pool_size"])
    confidence = float(config["confidence_level"])
    rows = []
    for included in config["screening_yield_scenarios"][
        "possible_included_counts"
    ]:
        included = int(included)
        lower, upper = wilson_interval(
            included,
            reference_size,
            confidence_level=confidence,
        )
        rows.append(
            {
                "reference_papers": reference_size,
                "included_papers": included,
                "observed_inclusion_rate": included / reference_size,
                "wilson_lower": lower,
                "wilson_upper": upper,
                "projected_eligible_point": round(
                    candidate_pool * included / reference_size
                ),
                "projected_eligible_lower": math.floor(
                    candidate_pool * lower
                ),
                "projected_eligible_upper": math.ceil(
                    candidate_pool * upper
                ),
            }
        )
    return rows


def assess_learning_curve_stability(
    points: Iterable[dict[str, Any]],
    *,
    metric: str,
    practical_tolerance: float,
    consecutive_intervals: int = 2,
) -> dict[str, Any]:
    ordered = sorted(points, key=lambda row: int(row["train_papers"]))
    if practical_tolerance <= 0:
        raise ValueError("practical_tolerance must be positive")
    if consecutive_intervals < 1:
        raise ValueError("consecutive_intervals must be positive")
    if len(ordered) < consecutive_intervals + 1:
        return {
            "status": "insufficient_learning_curve_points",
            "stable": False,
            "points": len(ordered),
        }
    recent = ordered[-(consecutive_intervals + 1) :]
    improvements = [
        float(previous[metric]) - float(current[metric])
        for previous, current in zip(recent, recent[1:])
    ]
    return {
        "status": "assessed",
        "stable": all(
            abs(improvement) <= practical_tolerance
            for improvement in improvements
        ),
        "metric": metric,
        "practical_tolerance": practical_tolerance,
        "recent_improvements": improvements,
        "last_train_papers": int(recent[-1]["train_papers"]),
    }


def find_learning_curve_plateau(
    points: Iterable[dict[str, Any]],
    *,
    metric: str,
    practical_tolerance: float,
    consecutive_intervals: int = 2,
) -> dict[str, Any]:
    ordered = sorted(points, key=lambda row: int(row["train_papers"]))
    if practical_tolerance <= 0:
        raise ValueError("practical_tolerance must be positive")
    if consecutive_intervals < 1:
        raise ValueError("consecutive_intervals must be positive")
    if len(ordered) < consecutive_intervals + 1:
        return {
            "status": "insufficient_learning_curve_points",
            "stable": False,
            "points": len(ordered),
        }
    for end in range(consecutive_intervals, len(ordered)):
        window = ordered[end - consecutive_intervals : end + 1]
        improvements = [
            float(previous[metric]) - float(current[metric])
            for previous, current in zip(window, window[1:])
        ]
        if all(
            abs(improvement) <= practical_tolerance
            for improvement in improvements
        ):
            return {
                "status": "plateau_detected",
                "stable": True,
                "metric": metric,
                "practical_tolerance": practical_tolerance,
                "consecutive_intervals": consecutive_intervals,
                "recommended_train_papers": int(
                    window[-1]["train_papers"]
                ),
                "interval_improvements": improvements,
            }
    return {
        "status": "plateau_not_detected",
        "stable": False,
        "metric": metric,
        "practical_tolerance": practical_tolerance,
        "consecutive_intervals": consecutive_intervals,
        "last_train_papers": int(ordered[-1]["train_papers"]),
    }


def build_sample_size_report(config: dict[str, Any]) -> dict[str, Any]:
    return {
        "study_id": config["study_id"],
        "status": "prepared_pending_observed_data",
        "formal_sample_size_frozen": False,
        "candidate_pool_size": config["candidate_pool_size"],
        "screening_reference_size": config["screening_reference_size"],
        "gold_precision_scenarios": build_precision_scenarios(config),
        "screening_yield_scenarios": build_screening_yield_scenarios(
            config
        ),
        "prediction_learning_stability": config[
            "prediction_learning_stability"
        ],
        "interpretation": config["interpretation"],
    }
