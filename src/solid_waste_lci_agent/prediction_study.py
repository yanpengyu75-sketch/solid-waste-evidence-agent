from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


TARGET = "compressive_strength_28d_mpa"
IDENTIFIERS = {
    "paper_id",
    "record_id",
    "author_group",
    "split",
    "method",
    "model_ready",
    "review_items",
    "run_status",
    "source_evidence",
    "source_run_result",
    "component_amounts_kg_m3",
    "component_mass_fractions",
    "component_reported_dosages",
    "component_dosage_bases",
    "component_roles",
    "candidate_dataset_status",
    "human_inclusion_status",
    "selection_rank",
    "journal",
    "year",
    "waste_class",
}
ENGINEERING_COLUMNS = {
    "water_binder_ratio",
    "liquid_binder_ratio",
    "activator_modulus",
    "activator_concentration_mol_l",
    "curing_temperature_c",
    "curing_regime",
    "relative_humidity_pct",
    "specimen_geometry",
    "test_standard",
    "component_basis",
}
ENGINEERING_PREFIXES = (
    "component_fraction__",
    "component_kg_m3__",
    "component_dosage__",
    "role_fraction__",
    "role_kg_m3__",
    "role_dosage__",
)


@dataclass(frozen=True)
class PredictionIssue:
    severity: str
    code: str
    message: str


def validate_prediction_table(frame: pd.DataFrame) -> list[PredictionIssue]:
    issues = []
    required = {"paper_id", "record_id", TARGET}
    missing = sorted(required - set(frame.columns))
    if missing:
        issues.append(
            PredictionIssue(
                "error",
                "missing_columns",
                f"missing required columns: {missing}",
            )
        )
        return issues
    duplicate_ids = frame.duplicated(["paper_id", "record_id"]).sum()
    if duplicate_ids:
        issues.append(
            PredictionIssue(
                "error",
                "duplicate_records",
                f"{duplicate_ids} duplicate paper/record pairs",
            )
        )
    if "split" in frame.columns:
        cross = (
            frame.groupby("paper_id")["split"].nunique(dropna=True) > 1
        ).sum()
        if cross:
            issues.append(
                PredictionIssue(
                    "error",
                    "paper_crosses_split",
                    f"{cross} papers occur in multiple splits",
                )
            )
        if "author_group" in frame.columns:
            author_cross = (
                frame.groupby("author_group")["split"].nunique(dropna=True)
                > 1
            ).sum()
            if author_cross:
                issues.append(
                    PredictionIssue(
                        "error",
                        "author_group_crosses_split",
                        f"{author_cross} author groups occur in multiple splits",
                    )
                )
    if not pd.api.types.is_numeric_dtype(frame[TARGET]):
        issues.append(
            PredictionIssue(
                "error",
                "non_numeric_target",
                f"{TARGET} must be numeric",
            )
        )
    normalized = normalize_prediction_frame(frame)
    columns = feature_columns(normalized)
    if not columns:
        issues.append(
            PredictionIssue(
                "error",
                "no_engineering_features",
                "no eligible engineering predictor columns were found",
            )
        )
        return issues
    collision_groups = _conflicting_feature_groups(
        normalized,
        columns=columns,
    )
    if collision_groups:
        issues.append(
            PredictionIssue(
                "error",
                "conflicting_targets_for_identical_features",
                (
                    f"{len(collision_groups)} within-paper feature "
                    "signatures have conflicting targets"
                ),
            )
        )
    return issues


def feature_columns(frame: pd.DataFrame) -> list[str]:
    return [
        column
        for column in frame.columns
        if (
            column in ENGINEERING_COLUMNS
            or column.startswith(ENGINEERING_PREFIXES)
            or (
                column.startswith("component_")
                and column.endswith(
                    ("_kg_m3", "_mass_fraction", "_reported_dosage")
                )
                and column not in IDENTIFIERS
            )
        )
    ]


def _mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return {}
    text = str(value).strip()
    if not text:
        return {}
    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _safe_feature_token(value: Any) -> str:
    token = re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower())
    return token.strip("_") or "other"


def normalize_prediction_frame(frame: pd.DataFrame) -> pd.DataFrame:
    normalized = frame.copy()
    generated_prefixes = (
        "component_fraction__",
        "component_kg_m3__",
        "component_dosage__",
        "role_fraction__",
        "role_kg_m3__",
        "role_dosage__",
    )
    generated_columns = [
        column
        for column in normalized.columns
        if column.startswith(generated_prefixes)
        or column
        in {
            "component_fraction_reported_count",
            "component_amount_reported_count",
        }
    ]
    if generated_columns:
        normalized = normalized.drop(columns=generated_columns)
    if TARGET in normalized:
        normalized[TARGET] = pd.to_numeric(
            normalized[TARGET],
            errors="coerce",
        )
    feature_rows = []
    for _, row in normalized.iterrows():
        component_fractions = _mapping(
            row.get("component_mass_fractions")
        )
        component_amounts = _mapping(row.get("component_amounts_kg_m3"))
        component_dosages = _mapping(
            row.get("component_reported_dosages")
        )
        component_roles = _mapping(row.get("component_roles"))
        features: dict[str, float] = {}
        for component, value in component_fractions.items():
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            component_token = _safe_feature_token(component)
            features[f"component_fraction__{component_token}"] = numeric
            role = _safe_feature_token(
                component_roles.get(component, "other")
            )
            role_key = f"role_fraction__{role}"
            features[role_key] = features.get(role_key, 0.0) + numeric
        for component, value in component_amounts.items():
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            component_token = _safe_feature_token(component)
            features[f"component_kg_m3__{component_token}"] = numeric
            role = _safe_feature_token(
                component_roles.get(component, "other")
            )
            role_key = f"role_kg_m3__{role}"
            features[role_key] = features.get(role_key, 0.0) + numeric
        for component, value in component_dosages.items():
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            component_token = _safe_feature_token(component)
            features[f"component_dosage__{component_token}"] = numeric
            role = _safe_feature_token(
                component_roles.get(component, "other")
            )
            role_key = f"role_dosage__{role}"
            features[role_key] = features.get(role_key, 0.0) + numeric
        features["component_fraction_reported_count"] = float(
            len(component_fractions)
        )
        features["component_amount_reported_count"] = float(
            len(component_amounts)
        )
        feature_rows.append(features)
    if feature_rows:
        expanded = pd.DataFrame(feature_rows, index=normalized.index)
        normalized = pd.concat([normalized, expanded], axis=1)
    return normalized


def _signature_value(value: Any) -> Any:
    if value is None or (
        isinstance(value, (float, np.floating)) and np.isnan(value)
    ):
        return None
    if isinstance(value, (float, np.floating)):
        return round(float(value), 10)
    if isinstance(value, (int, np.integer)):
        return int(value)
    return str(value)


def _conflicting_feature_groups(
    frame: pd.DataFrame,
    *,
    columns: list[str],
) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[int]] = {}
    for index, row in frame.iterrows():
        signature = (
            str(row["paper_id"]),
            *(_signature_value(row.get(column)) for column in columns),
        )
        groups.setdefault(signature, []).append(index)
    conflicts = []
    for indices in groups.values():
        targets = {
            round(float(frame.loc[index, TARGET]), 8)
            for index in indices
            if pd.notna(frame.loc[index, TARGET])
        }
        if len(indices) > 1 and len(targets) > 1:
            conflicts.append(
                {
                    "paper_id": str(frame.loc[indices[0], "paper_id"]),
                    "record_ids": [
                        str(frame.loc[index, "record_id"])
                        for index in indices
                    ],
                    "targets": sorted(targets),
                }
            )
    return conflicts


def _pipeline(
    frame: pd.DataFrame,
    *,
    algorithm: str,
    random_state: int,
) -> Pipeline:
    columns = feature_columns(frame)
    numeric = [
        column
        for column in columns
        if pd.api.types.is_numeric_dtype(frame[column])
    ]
    categorical = [column for column in columns if column not in numeric]
    transformers = []
    if numeric:
        transformers.append(
            (
                "numeric",
                Pipeline(
                    [
                        ("impute", SimpleImputer(strategy="median")),
                        ("scale", StandardScaler()),
                    ]
                ),
                numeric,
            )
        )
    if categorical:
        transformers.append(
            (
                "categorical",
                Pipeline(
                    [
                        (
                            "impute",
                            SimpleImputer(
                                strategy="constant",
                                fill_value="not_reported",
                            ),
                        ),
                        (
                            "onehot",
                            OneHotEncoder(
                                handle_unknown="ignore",
                                sparse_output=False,
                            ),
                        ),
                    ]
                ),
                categorical,
            )
        )
    preprocess = ColumnTransformer(transformers, remainder="drop")
    estimators = {
        "dummy_median": DummyRegressor(strategy="median"),
        "ridge": Ridge(alpha=1.0),
        "random_forest": RandomForestRegressor(
            n_estimators=150,
            min_samples_leaf=2,
            random_state=random_state,
            n_jobs=-1,
        ),
        "extra_trees": ExtraTreesRegressor(
            n_estimators=150,
            min_samples_leaf=2,
            random_state=random_state,
            n_jobs=-1,
        ),
    }
    if algorithm not in estimators:
        raise ValueError(f"unknown algorithm: {algorithm}")
    return Pipeline(
        [
            ("preprocess", preprocess),
            ("model", estimators[algorithm]),
        ]
    )


def _align_features(
    train: pd.DataFrame,
    test: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    columns = feature_columns(train)
    train_x = train.reindex(columns=columns)
    test_x = test.reindex(columns=columns)
    return train_x, test_x


def fit_and_evaluate(
    train: pd.DataFrame,
    test: pd.DataFrame,
    *,
    algorithm: str,
    random_state: int = 20260714,
) -> dict[str, Any]:
    train = normalize_prediction_frame(train)
    test = normalize_prediction_frame(test)
    if train[TARGET].isna().any() or test[TARGET].isna().any():
        raise ValueError("prediction target contains missing/non-numeric values")
    train_x, test_x = _align_features(train, test)
    train_for_pipeline = train_x.copy()
    train_for_pipeline[TARGET] = train[TARGET].to_numpy()
    pipeline = _pipeline(
        train_for_pipeline,
        algorithm=algorithm,
        random_state=random_state,
    )
    pipeline.fit(train_x, train[TARGET])
    prediction = pipeline.predict(test_x)
    truth = test[TARGET].to_numpy()
    return {
        "algorithm": algorithm,
        "train_rows": len(train),
        "train_papers": train["paper_id"].nunique(),
        "test_rows": len(test),
        "test_papers": test["paper_id"].nunique(),
        "mae_mpa": float(mean_absolute_error(truth, prediction)),
        "rmse_mpa": float(mean_squared_error(truth, prediction) ** 0.5),
        "r2": (
            float(r2_score(truth, prediction))
            if len(test) >= 2
            else None
        ),
        "predictions": [
            {
                "paper_id": paper_id,
                "record_id": record_id,
                "observed_mpa": float(observed),
                "predicted_mpa": float(predicted),
            }
            for paper_id, record_id, observed, predicted in zip(
                test["paper_id"],
                test["record_id"],
                truth,
                prediction,
                strict=True,
            )
        ],
    }


def learning_curve_by_paper(
    train: pd.DataFrame,
    test: pd.DataFrame,
    *,
    algorithm: str,
    paper_counts: list[int],
    repeats: int = 5,
    random_state: int = 20260714,
) -> list[dict[str, Any]]:
    papers = np.array(sorted(train["paper_id"].unique()))
    rows = []
    for count in sorted(set(paper_counts)):
        if count > len(papers) or count < 2:
            continue
        metrics = []
        for repeat in range(repeats):
            rng = np.random.default_rng(random_state + count * 100 + repeat)
            chosen = set(rng.choice(papers, size=count, replace=False))
            subset = train[train["paper_id"].isin(chosen)]
            result = fit_and_evaluate(
                subset,
                test,
                algorithm=algorithm,
                random_state=random_state + repeat,
            )
            metrics.append(result)
        rows.append(
            {
                "algorithm": algorithm,
                "train_papers": count,
                "repeats": repeats,
                "mae_mean_mpa": float(
                    np.mean([item["mae_mpa"] for item in metrics])
                ),
                "mae_std_mpa": float(
                    np.std([item["mae_mpa"] for item in metrics], ddof=0)
                ),
                "rmse_mean_mpa": float(
                    np.mean([item["rmse_mpa"] for item in metrics])
                ),
                "rmse_std_mpa": float(
                    np.std([item["rmse_mpa"] for item in metrics], ddof=0)
                ),
            }
        )
    return rows


def cross_validated_learning_curve_by_paper(
    frame: pd.DataFrame,
    *,
    algorithm: str,
    paper_counts: list[int],
    repeats: int = 10,
    test_fraction: float = 0.2,
    random_state: int = 20260714,
) -> list[dict[str, Any]]:
    papers = np.array(sorted(frame["paper_id"].dropna().unique()))
    if not 0 < test_fraction < 0.5:
        raise ValueError("test_fraction must be between zero and 0.5")
    if repeats < 2:
        raise ValueError("repeats must be at least two")
    if len(papers) < 5:
        return []
    test_count = max(2, math.ceil(len(papers) * test_fraction))
    test_count = min(test_count, len(papers) - 2)
    metrics_by_count: dict[int, list[dict[str, Any]]] = {}
    for repeat in range(repeats):
        rng = np.random.default_rng(random_state + repeat)
        shuffled = rng.permutation(papers)
        test_papers = set(shuffled[:test_count])
        training_pool = shuffled[test_count:]
        test = frame[frame["paper_id"].isin(test_papers)]
        for count in sorted(set(paper_counts)):
            if count < 2 or count > len(training_pool):
                continue
            chosen = set(training_pool[:count])
            train = frame[frame["paper_id"].isin(chosen)]
            result = fit_and_evaluate(
                train,
                test,
                algorithm=algorithm,
                random_state=random_state + repeat,
            )
            metrics_by_count.setdefault(count, []).append(result)
    rows = []
    for count, metrics in sorted(metrics_by_count.items()):
        mae_values = np.array([item["mae_mpa"] for item in metrics])
        rmse_values = np.array([item["rmse_mpa"] for item in metrics])
        rows.append(
            {
                "algorithm": algorithm,
                "train_papers": count,
                "test_papers_per_repeat": test_count,
                "repeats": len(metrics),
                "mae_mean_mpa": float(np.mean(mae_values)),
                "mae_std_mpa": float(np.std(mae_values, ddof=0)),
                "mae_ci95_half_width_mpa": float(
                    1.96 * np.std(mae_values, ddof=1)
                    / math.sqrt(len(mae_values))
                ),
                "rmse_mean_mpa": float(np.mean(rmse_values)),
                "rmse_std_mpa": float(np.std(rmse_values, ddof=0)),
            }
        )
    return rows
