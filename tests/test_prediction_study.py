from __future__ import annotations

import numpy as np
import pandas as pd

from solid_waste_lci_agent.prediction_study import (
    cross_validated_learning_curve_by_paper,
    feature_columns,
    fit_and_evaluate,
    learning_curve_by_paper,
    normalize_prediction_frame,
    validate_prediction_table,
)


def synthetic_frame(papers: int = 12) -> pd.DataFrame:
    rows = []
    for paper in range(papers):
        for mixture in range(3):
            cement = 300 + paper * 2
            water = 150 + mixture * 5
            slag = mixture * 40
            strength = 20 + 0.05 * cement - 0.04 * water + 0.03 * slag
            rows.append(
                {
                    "paper_id": f"p{paper}",
                    "record_id": f"m{mixture}",
                    "author_group": f"a{paper}",
                    "split": "train" if paper < papers - 2 else "sealed_test",
                    "compressive_strength_28d_mpa": strength,
                    "component_cement_kg_m3": cement,
                    "component_water_kg_m3": water,
                    "component_slag_kg_m3": slag,
                    "curing_regime": "water",
                }
            )
    return pd.DataFrame(rows)


def test_prediction_table_and_grouped_model() -> None:
    frame = synthetic_frame()
    assert not [
        issue for issue in validate_prediction_table(frame)
        if issue.severity == "error"
    ]
    train = frame[frame["split"] == "train"]
    test = frame[frame["split"] == "sealed_test"]
    result = fit_and_evaluate(train, test, algorithm="ridge")
    assert result["train_papers"] == 10
    assert np.isfinite(result["mae_mpa"])
    assert result["mae_mpa"] < 1


def test_learning_curve_uses_paper_counts() -> None:
    frame = synthetic_frame()
    train = frame[frame["split"] == "train"]
    test = frame[frame["split"] == "sealed_test"]
    curve = learning_curve_by_paper(
        train,
        test,
        algorithm="ridge",
        paper_counts=[2, 5, 20],
        repeats=2,
    )
    assert [row["train_papers"] for row in curve] == [2, 5]


def test_component_dicts_become_numeric_features() -> None:
    frame = pd.DataFrame(
        [
            {
                "paper_id": "p1",
                "record_id": "m1",
                "compressive_strength_28d_mpa": 30.0,
                "component_mass_fractions": {
                    "fly_ash": 0.4,
                    "water": 0.2,
                },
                "component_roles": {
                    "fly_ash": "waste_binder",
                    "water": "water",
                },
            }
        ]
    )
    normalized = normalize_prediction_frame(frame)
    assert normalized.loc[0, "component_fraction__fly_ash"] == 0.4
    assert normalized.loc[0, "role_fraction__waste_binder"] == 0.4
    assert normalized.loc[0, "component_fraction_reported_count"] == 2


def test_reported_dosage_dict_becomes_engineering_feature() -> None:
    frame = pd.DataFrame(
        [
            {
                "paper_id": "p1",
                "record_id": "m1",
                "compressive_strength_28d_mpa": 30.0,
                "component_reported_dosages": {"fiber": 0.01},
                "component_roles": {"fiber": "fiber"},
            }
        ]
    )
    normalized = normalize_prediction_frame(frame)
    assert normalized.loc[0, "component_dosage__fiber"] == 0.01
    assert normalized.loc[0, "role_dosage__fiber"] == 0.01


def test_identical_features_with_conflicting_targets_are_rejected() -> None:
    frame = pd.DataFrame(
        [
            {
                "paper_id": "p1",
                "record_id": "m1",
                "compressive_strength_28d_mpa": 30.0,
                "component_cement_kg_m3": 400.0,
                "component_water_kg_m3": 200.0,
            },
            {
                "paper_id": "p1",
                "record_id": "m2",
                "compressive_strength_28d_mpa": 35.0,
                "component_cement_kg_m3": 400.0,
                "component_water_kg_m3": 200.0,
            },
        ]
    )
    issues = validate_prediction_table(frame)
    assert any(
        issue.code == "conflicting_targets_for_identical_features"
        for issue in issues
    )


def test_metadata_columns_are_not_prediction_features() -> None:
    frame = synthetic_frame(4)
    frame["selection_rank"] = range(len(frame))
    frame["journal"] = "Journal A"
    frame["waste_class"] = "fly_ash"
    frame["year"] = 2024
    normalized = normalize_prediction_frame(frame)
    features = feature_columns(normalized)
    assert not {
        "selection_rank",
        "journal",
        "waste_class",
        "year",
    }.intersection(features)


def test_cross_validated_curve_holds_out_whole_papers() -> None:
    frame = synthetic_frame(16)
    curve = cross_validated_learning_curve_by_paper(
        frame,
        algorithm="ridge",
        paper_counts=[2, 5, 10, 20],
        repeats=3,
    )
    assert [row["train_papers"] for row in curve] == [2, 5, 10]
    assert all(row["test_papers_per_repeat"] == 4 for row in curve)
    assert all(np.isfinite(row["mae_mean_mpa"]) for row in curve)
