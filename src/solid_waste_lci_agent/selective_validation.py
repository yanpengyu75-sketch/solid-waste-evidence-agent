from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .evidence_readiness import ReadinessState


ACCEPTED_STATES = {"reconstructible", "decision_stress_test_ready"}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SelectiveValidationRow(StrictModel):
    item_id: str
    method: str
    predicted_state: ReadinessState
    reference_state: ReadinessState
    selection_score: float = Field(ge=0, le=1)
    evidence_location_correct: bool | None = None

    @model_validator(mode="after")
    def validate_identifiers(self) -> "SelectiveValidationRow":
        if not self.item_id.strip():
            raise ValueError("item_id must not be empty")
        if not self.method.strip():
            raise ValueError("method must not be empty")
        return self


class RiskCoveragePoint(StrictModel):
    threshold: float
    retained_items: int
    coverage: float
    accepted_items: int
    unsafe_acceptances: int
    selective_risk: float | None


class MethodSelectiveMetrics(StrictModel):
    method: str
    item_count: int
    accepted_count: int
    true_accept_count: int
    unsafe_accept_count: int
    reference_accept_count: int
    reference_nonaccept_count: int
    coverage: float
    precision_among_acceptances: float | None
    unsafe_acceptance_rate: float | None
    accepted_claim_recall: float | None
    evidence_location_accuracy: float | None
    risk_coverage_curve: list[RiskCoveragePoint]
    utility_by_incorrect_accept_penalty: dict[str, float]


class SelectiveValidationResult(StrictModel):
    evaluation_id: str
    status: str
    methods: list[MethodSelectiveMetrics]
    item_count_by_method: dict[str, int]
    paired_item_set_equal: bool
    issues: list[str] = Field(default_factory=list)
    claim_boundary: str


def _optional_ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _risk_coverage(rows: list[SelectiveValidationRow]) -> list[RiskCoveragePoint]:
    thresholds = sorted(
        {row.selection_score for row in rows},
        reverse=True,
    )
    points: list[RiskCoveragePoint] = []
    for threshold in thresholds:
        retained = [
            row for row in rows if row.selection_score >= threshold
        ]
        accepted = [
            row
            for row in retained
            if row.predicted_state in ACCEPTED_STATES
        ]
        unsafe = sum(
            row.reference_state not in ACCEPTED_STATES
            for row in accepted
        )
        points.append(
            RiskCoveragePoint(
                threshold=threshold,
                retained_items=len(retained),
                coverage=len(retained) / len(rows),
                accepted_items=len(accepted),
                unsafe_acceptances=unsafe,
                selective_risk=_optional_ratio(unsafe, len(accepted)),
            )
        )
    return points


def _utility(
    rows: list[SelectiveValidationRow],
    *,
    incorrect_accept_penalty: float,
) -> float:
    score = 0.0
    for row in rows:
        predicted_accept = row.predicted_state in ACCEPTED_STATES
        reference_accept = row.reference_state in ACCEPTED_STATES
        if predicted_accept and reference_accept:
            score += 1.0
        elif predicted_accept and not reference_accept:
            score -= incorrect_accept_penalty
        # Abstention and conservative rejection have zero utility. This
        # deliberately makes unsupported acceptance more costly without
        # inventing a reward for answering every item.
    return score / len(rows)


def evaluate_selective_validation(
    rows: list[SelectiveValidationRow],
    *,
    evaluation_id: str,
    incorrect_accept_penalties: tuple[float, ...] = (2.0, 5.0, 10.0),
) -> SelectiveValidationResult:
    if not rows:
        raise ValueError("selective validation requires at least one row")
    grouped: dict[str, list[SelectiveValidationRow]] = defaultdict(list)
    for row in rows:
        grouped[row.method].append(row)

    item_sets = {
        method: {row.item_id for row in method_rows}
        for method, method_rows in grouped.items()
    }
    paired = len({frozenset(items) for items in item_sets.values()}) == 1
    issues: list[str] = []
    if not paired:
        issues.append("methods_do_not_share_the_same_item_set")

    metrics: list[MethodSelectiveMetrics] = []
    for method in sorted(grouped):
        method_rows = grouped[method]
        if len({row.item_id for row in method_rows}) != len(method_rows):
            raise ValueError(f"duplicate item_id within method {method!r}")
        accepted = [
            row
            for row in method_rows
            if row.predicted_state in ACCEPTED_STATES
        ]
        true_accept = sum(
            row.reference_state in ACCEPTED_STATES for row in accepted
        )
        unsafe = len(accepted) - true_accept
        reference_accept = sum(
            row.reference_state in ACCEPTED_STATES
            for row in method_rows
        )
        reference_nonaccept = len(method_rows) - reference_accept
        evidence_rows = [
            row
            for row in method_rows
            if row.evidence_location_correct is not None
        ]
        evidence_correct = sum(
            row.evidence_location_correct is True for row in evidence_rows
        )
        utility = {
            f"{penalty:g}": _utility(
                method_rows,
                incorrect_accept_penalty=penalty,
            )
            for penalty in incorrect_accept_penalties
            if math.isfinite(penalty) and penalty > 0
        }
        metrics.append(
            MethodSelectiveMetrics(
                method=method,
                item_count=len(method_rows),
                accepted_count=len(accepted),
                true_accept_count=true_accept,
                unsafe_accept_count=unsafe,
                reference_accept_count=reference_accept,
                reference_nonaccept_count=reference_nonaccept,
                coverage=len(accepted) / len(method_rows),
                precision_among_acceptances=_optional_ratio(
                    true_accept,
                    len(accepted),
                ),
                unsafe_acceptance_rate=_optional_ratio(
                    unsafe,
                    reference_nonaccept,
                ),
                accepted_claim_recall=_optional_ratio(
                    true_accept,
                    reference_accept,
                ),
                evidence_location_accuracy=_optional_ratio(
                    evidence_correct,
                    len(evidence_rows),
                ),
                risk_coverage_curve=_risk_coverage(method_rows),
                utility_by_incorrect_accept_penalty=utility,
            )
        )
    return SelectiveValidationResult(
        evaluation_id=evaluation_id,
        status="complete" if paired else "needs_review",
        methods=metrics,
        item_count_by_method={
            method: len(method_rows)
            for method, method_rows in sorted(grouped.items())
        },
        paired_item_set_equal=paired,
        issues=issues,
        claim_boundary=(
            "These metrics evaluate selective readiness acceptance against "
            "an independent reference. They do not measure process-specific "
            "field accuracy or technology-performance prediction."
        ),
    )


def load_selective_validation_rows(
    path: str | Path,
) -> list[SelectiveValidationRow]:
    path = Path(path)
    if path.suffix.casefold() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            raw_rows: list[dict[str, Any]] = list(csv.DictReader(stream))
        for row in raw_rows:
            row["selection_score"] = float(row["selection_score"])
            value = str(row.get("evidence_location_correct", "")).strip()
            row["evidence_location_correct"] = (
                None
                if not value
                else value.casefold() in {"1", "true", "yes"}
            )
    elif path.suffix.casefold() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw_rows = payload.get("rows", payload) if isinstance(
            payload, dict
        ) else payload
        if not isinstance(raw_rows, list):
            raise ValueError("JSON input must contain a row list")
    else:
        raise ValueError("selective validation input must be CSV or JSON")
    return [
        SelectiveValidationRow.model_validate(row) for row in raw_rows
    ]
