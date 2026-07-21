from __future__ import annotations

import hashlib
from pathlib import Path

from solid_waste_lci_agent.decision_robustness import (
    DecisionRobustnessSpec,
    run_decision_robustness,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _spec(path: Path, **overrides: object) -> DecisionRobustnessSpec:
    payload = {
        "analysis_id": "decision_1",
        "claim_id": "claim_1",
        "source_path": path.name,
        "source_sha256": _sha(path),
        "source_type": "derived_inventory_verified_against_sources",
        "alternative_column": "alternative",
        "intercept_column": "intercept",
        "coefficient_prefix": "coef__",
        "objective": "minimize",
        "stressors": [
            {
                "name": "electricity",
                "low": 0.0,
                "baseline": 0.5,
                "high": 1.0,
                "unit": "kg CO2-eq kWh-1",
            },
            {
                "name": "transport",
                "low": 0.0,
                "baseline": 1.0,
                "high": 2.0,
                "unit": "normalized",
            },
        ],
        "source_locator": "verified foreground inventory table",
        "tie_tolerance": 1e-9,
    }
    payload.update(overrides)
    return DecisionRobustnessSpec.model_validate(payload)


def test_ranking_flip_and_fragility_are_detected(tmp_path: Path) -> None:
    source = tmp_path / "alternatives.csv"
    source.write_text(
        "alternative,intercept,coef__electricity,coef__transport\n"
        "Route A,1.0,4.0,0.0\n"
        "Route B,2.0,0.0,0.2\n",
        encoding="utf-8",
    )
    result = run_decision_robustness(_spec(source), root=tmp_path)
    assert result.status == "completed"
    assert result.baseline_winner == "Route B"
    assert result.corner_scenario_count == 4
    assert result.ranking_flip_count > 0
    assert result.one_at_a_time_flip_stressors == ["electricity"]
    assert result.dominant_fragility_source == "electricity"
    assert result.ranking_preservation_fraction is not None
    assert result.ranking_preservation_fraction < 1.0


def test_stable_ranking_is_preserved(tmp_path: Path) -> None:
    source = tmp_path / "alternatives.csv"
    source.write_text(
        "alternative,intercept,coef__electricity,coef__transport\n"
        "Route A,1.0,0.1,0.1\n"
        "Route B,4.0,0.2,0.2\n",
        encoding="utf-8",
    )
    result = run_decision_robustness(_spec(source), root=tmp_path)
    assert result.status == "completed"
    assert result.baseline_winner == "Route A"
    assert result.ranking_flip_count == 0
    assert result.ranking_preservation_fraction == 1.0
    assert result.one_at_a_time_flip_stressors == []


def test_tied_baseline_requires_review(tmp_path: Path) -> None:
    source = tmp_path / "alternatives.csv"
    source.write_text(
        "alternative,intercept,coef__electricity,coef__transport\n"
        "Route A,1.0,0.0,0.0\n"
        "Route B,1.0,0.0,0.0\n",
        encoding="utf-8",
    )
    result = run_decision_robustness(_spec(source), root=tmp_path)
    assert result.status == "needs_review"
    assert result.baseline_winner is None
    assert result.review_items == ["baseline_winner_is_tied"]


def test_missing_coefficient_fails_closed(tmp_path: Path) -> None:
    source = tmp_path / "alternatives.csv"
    source.write_text(
        "alternative,intercept,coef__electricity\n"
        "Route A,1.0,0.1\n"
        "Route B,2.0,0.2\n",
        encoding="utf-8",
    )
    result = run_decision_robustness(_spec(source), root=tmp_path)
    assert result.status == "failed"
    assert "coef__transport is not numeric" in result.review_items[0]


def test_source_hash_mismatch_fails_closed(tmp_path: Path) -> None:
    source = tmp_path / "alternatives.csv"
    source.write_text(
        "alternative,intercept,coef__electricity,coef__transport\n"
        "Route A,1.0,0.1,0.1\n"
        "Route B,2.0,0.2,0.2\n",
        encoding="utf-8",
    )
    result = run_decision_robustness(
        _spec(source, source_sha256="0" * 64),
        root=tmp_path,
    )
    assert result.status == "failed"
    assert result.review_items == ["source_hash_mismatch"]
