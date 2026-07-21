from __future__ import annotations

import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Stressor(StrictModel):
    name: str
    low: float
    baseline: float
    high: float
    unit: str | None = None

    @model_validator(mode="after")
    def validate_order(self) -> "Stressor":
        if not self.low <= self.baseline <= self.high:
            raise ValueError(
                f"stressor {self.name!r} must satisfy low <= baseline <= high"
            )
        return self


class DecisionRobustnessSpec(StrictModel):
    analysis_id: str
    claim_id: str
    source_path: str
    source_sha256: str
    source_type: Literal[
        "reported_table",
        "publisher_dataset",
        "author_dataset",
        "derived_inventory_verified_against_sources",
    ]
    alternative_column: str = "alternative"
    intercept_column: str = "intercept"
    coefficient_prefix: str = "coef__"
    objective: Literal["minimize", "maximize"]
    stressors: list[Stressor]
    source_locator: str
    tie_tolerance: float = Field(default=1e-9, ge=0)

    @model_validator(mode="after")
    def validate_stressors(self) -> "DecisionRobustnessSpec":
        names = [item.name for item in self.stressors]
        if not names:
            raise ValueError("at least one stressor is required")
        if len(names) != len(set(names)):
            raise ValueError("stressor names must be unique")
        if len(names) > 10:
            raise ValueError(
                "corner analysis is limited to ten stressors"
            )
        return self


class ScenarioResult(StrictModel):
    scenario_id: str
    stressor_values: dict[str, float]
    scores: dict[str, float]
    ranking: list[str]
    winner: str | None
    tied_winners: list[str] = Field(default_factory=list)
    differs_from_baseline: bool | None


class DecisionRobustnessResult(StrictModel):
    analysis_id: str
    claim_id: str
    status: Literal["completed", "needs_review", "failed"]
    source_hash_verified: bool
    alternative_count: int
    stressor_count: int
    baseline_ranking: list[str]
    baseline_winner: str | None
    corner_scenario_count: int
    ranking_flip_count: int
    ranking_preservation_fraction: float | None
    tie_or_indeterminate_count: int
    one_at_a_time_flip_stressors: list[str]
    dominant_fragility_source: str | None
    scenarios: list[ScenarioResult]
    review_items: list[str] = Field(default_factory=list)
    audit_log: list[dict[str, Any]] = Field(default_factory=list)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _number(value: Any, *, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} is boolean, not numeric")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} is not numeric: {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} is not finite")
    return number


def _read_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix.casefold() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    if path.suffix.casefold() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            payload = payload.get("rows")
        if not isinstance(payload, list) or not all(
            isinstance(row, dict) for row in payload
        ):
            raise ValueError("JSON source must contain a list of row objects")
        return payload
    raise ValueError("decision source must be CSV or JSON")


def _failure(
    spec: DecisionRobustnessSpec,
    *,
    review_item: str,
    hash_verified: bool,
    audit_log: list[dict[str, Any]],
) -> DecisionRobustnessResult:
    return DecisionRobustnessResult(
        analysis_id=spec.analysis_id,
        claim_id=spec.claim_id,
        status="failed",
        source_hash_verified=hash_verified,
        alternative_count=0,
        stressor_count=len(spec.stressors),
        baseline_ranking=[],
        baseline_winner=None,
        corner_scenario_count=0,
        ranking_flip_count=0,
        ranking_preservation_fraction=None,
        tie_or_indeterminate_count=0,
        one_at_a_time_flip_stressors=[],
        dominant_fragility_source=None,
        scenarios=[],
        review_items=[review_item],
        audit_log=audit_log,
    )


def _rank(
    scores: dict[str, float],
    *,
    objective: Literal["minimize", "maximize"],
    tie_tolerance: float,
) -> tuple[list[str], str | None, list[str]]:
    ranking = sorted(
        scores,
        key=lambda item: (scores[item], item),
        reverse=objective == "maximize",
    )
    best_score = scores[ranking[0]]
    tied = [
        item
        for item in ranking
        if abs(scores[item] - best_score) <= tie_tolerance
    ]
    return ranking, ranking[0] if len(tied) == 1 else None, tied


def run_decision_robustness(
    spec: DecisionRobustnessSpec,
    *,
    root: str | Path,
) -> DecisionRobustnessResult:
    root = Path(root).resolve()
    source = (root / spec.source_path).resolve()
    audit_log: list[dict[str, Any]] = []
    if root not in source.parents:
        return _failure(
            spec,
            review_item="source_path_outside_root",
            hash_verified=False,
            audit_log=audit_log,
        )
    if not source.exists():
        return _failure(
            spec,
            review_item="source_file_missing",
            hash_verified=False,
            audit_log=audit_log,
        )
    observed_hash = _sha256(source)
    hash_verified = observed_hash == spec.source_sha256
    audit_log.append(
        {
            "event": "verify_source",
            "path": spec.source_path,
            "expected_sha256": spec.source_sha256,
            "observed_sha256": observed_hash,
            "verified": hash_verified,
        }
    )
    if not hash_verified:
        return _failure(
            spec,
            review_item="source_hash_mismatch",
            hash_verified=False,
            audit_log=audit_log,
        )
    try:
        rows = _read_rows(source)
    except ValueError as exc:
        return _failure(
            spec,
            review_item=str(exc),
            hash_verified=True,
            audit_log=audit_log,
        )
    if len(rows) < 2:
        return _failure(
            spec,
            review_item="at_least_two_alternatives_required",
            hash_verified=True,
            audit_log=audit_log,
        )

    alternatives: dict[str, tuple[float, dict[str, float]]] = {}
    try:
        for row in rows:
            name = str(row.get(spec.alternative_column, "")).strip()
            if not name:
                raise ValueError("alternative name is missing")
            if name in alternatives:
                raise ValueError(f"duplicate alternative: {name}")
            intercept = _number(
                row.get(spec.intercept_column),
                field=spec.intercept_column,
            )
            coefficients = {
                stressor.name: _number(
                    row.get(spec.coefficient_prefix + stressor.name),
                    field=spec.coefficient_prefix + stressor.name,
                )
                for stressor in spec.stressors
            }
            alternatives[name] = (intercept, coefficients)
    except ValueError as exc:
        return _failure(
            spec,
            review_item=str(exc),
            hash_verified=True,
            audit_log=audit_log,
        )

    def evaluate(
        scenario_id: str,
        values: dict[str, float],
        *,
        baseline_winner: str | None,
    ) -> ScenarioResult:
        scores = {
            alternative: intercept
            + sum(
                coefficients[name] * values[name]
                for name in values
            )
            for alternative, (
                intercept,
                coefficients,
            ) in alternatives.items()
        }
        ranking, winner, tied = _rank(
            scores,
            objective=spec.objective,
            tie_tolerance=spec.tie_tolerance,
        )
        differs = (
            None
            if winner is None or baseline_winner is None
            else winner != baseline_winner
        )
        return ScenarioResult(
            scenario_id=scenario_id,
            stressor_values=values,
            scores=scores,
            ranking=ranking,
            winner=winner,
            tied_winners=tied if winner is None else [],
            differs_from_baseline=differs,
        )

    baseline_values = {
        item.name: item.baseline for item in spec.stressors
    }
    baseline = evaluate(
        "baseline",
        baseline_values,
        baseline_winner=None,
    )
    if baseline.winner is None:
        return DecisionRobustnessResult(
            analysis_id=spec.analysis_id,
            claim_id=spec.claim_id,
            status="needs_review",
            source_hash_verified=True,
            alternative_count=len(alternatives),
            stressor_count=len(spec.stressors),
            baseline_ranking=baseline.ranking,
            baseline_winner=None,
            corner_scenario_count=0,
            ranking_flip_count=0,
            ranking_preservation_fraction=None,
            tie_or_indeterminate_count=1,
            one_at_a_time_flip_stressors=[],
            dominant_fragility_source=None,
            scenarios=[baseline],
            review_items=["baseline_winner_is_tied"],
            audit_log=audit_log,
        )

    corners: list[ScenarioResult] = []
    for index, choices in enumerate(
        itertools.product(
            *[(item.low, item.high) for item in spec.stressors]
        ),
        start=1,
    ):
        values = {
            item.name: value
            for item, value in zip(
                spec.stressors,
                choices,
                strict=True,
            )
        }
        corners.append(
            evaluate(
                f"corner_{index}",
                values,
                baseline_winner=baseline.winner,
            )
        )

    one_at_a_time_flips: list[str] = []
    one_at_a_time_scenarios: list[ScenarioResult] = []
    for stressor in spec.stressors:
        changed = False
        for label, value in [
            ("low", stressor.low),
            ("high", stressor.high),
        ]:
            values = dict(baseline_values)
            values[stressor.name] = value
            scenario = evaluate(
                f"one_at_a_time__{stressor.name}__{label}",
                values,
                baseline_winner=baseline.winner,
            )
            one_at_a_time_scenarios.append(scenario)
            changed = changed or scenario.differs_from_baseline is True
        if changed:
            one_at_a_time_flips.append(stressor.name)

    corner_flip_count = sum(
        scenario.differs_from_baseline is True for scenario in corners
    )
    indeterminate = sum(
        scenario.differs_from_baseline is None for scenario in corners
    )
    determinate_count = len(corners) - indeterminate
    preservation = (
        (determinate_count - corner_flip_count) / determinate_count
        if determinate_count
        else None
    )
    dominant = (
        one_at_a_time_flips[0]
        if len(one_at_a_time_flips) == 1
        else None
    )
    audit_log.append(
        {
            "event": "evaluate_decision_robustness",
            "baseline_winner": baseline.winner,
            "corner_scenario_count": len(corners),
            "ranking_flip_count": corner_flip_count,
            "tie_or_indeterminate_count": indeterminate,
            "one_at_a_time_flip_stressors": one_at_a_time_flips,
        }
    )
    return DecisionRobustnessResult(
        analysis_id=spec.analysis_id,
        claim_id=spec.claim_id,
        status="completed",
        source_hash_verified=True,
        alternative_count=len(alternatives),
        stressor_count=len(spec.stressors),
        baseline_ranking=baseline.ranking,
        baseline_winner=baseline.winner,
        corner_scenario_count=len(corners),
        ranking_flip_count=corner_flip_count,
        ranking_preservation_fraction=preservation,
        tie_or_indeterminate_count=indeterminate,
        one_at_a_time_flip_stressors=one_at_a_time_flips,
        dominant_fragility_source=dominant,
        scenarios=[
            baseline,
            *corners,
            *one_at_a_time_scenarios,
        ],
        review_items=[],
        audit_log=audit_log,
    )
