from __future__ import annotations

from typing import Any

import pandas as pd


REQUIRED_COLUMNS = {
    "paper_id",
    "process_family",
    "field_id",
    "gold_reported",
    "predicted_reported",
    "evidence_verified",
    "unit_valid",
    "conflict_free",
    "value_correct",
    "evidence_correct",
}


def _bool_series(frame: pd.DataFrame, column: str) -> pd.Series:
    values = frame[column]
    if values.dtype == bool:
        return values
    return values.astype(str).str.casefold().isin({"true", "1", "yes"})


def validate_ablation_table(frame: pd.DataFrame) -> list[str]:
    missing = sorted(REQUIRED_COLUMNS - set(frame.columns))
    issues = [f"missing columns: {missing}"] if missing else []
    if not missing and frame.duplicated(
        ["paper_id", "field_id"]
    ).any():
        issues.append("duplicate paper_id/field_id rows")
    return issues


def evaluate_ablation_variants(
    frame: pd.DataFrame,
    variants: dict[str, list[str]],
) -> list[dict[str, Any]]:
    issues = validate_ablation_table(frame)
    if issues:
        raise ValueError("; ".join(issues))
    gold = _bool_series(frame, "gold_reported")
    predicted = _bool_series(frame, "predicted_reported")
    value_correct = _bool_series(frame, "value_correct")
    evidence_correct = _bool_series(frame, "evidence_correct")
    correct = value_correct & evidence_correct
    results = []
    for name, gates in variants.items():
        accepted = predicted.copy()
        for gate in gates:
            if gate not in {
                "evidence_verified",
                "unit_valid",
                "conflict_free",
            }:
                raise ValueError(f"unsupported ablation gate: {gate}")
            accepted &= _bool_series(frame, gate)
        accepted_gold = accepted & gold
        correct_accepted = accepted_gold & correct
        unsupported = accepted & ~gold
        false_accept = accepted & (~gold | ~correct)
        results.append(
            {
                "variant": name,
                "required_gates": gates,
                "papers": int(frame["paper_id"].nunique()),
                "process_families": int(
                    frame["process_family"].nunique()
                ),
                "gold_reported_fields": int(gold.sum()),
                "accepted_fields": int(accepted.sum()),
                "accepted_gold_fields": int(accepted_gold.sum()),
                "correct_accepted_fields": int(correct_accepted.sum()),
                "unsupported_accepted_fields": int(unsupported.sum()),
                "field_coverage": (
                    float(accepted_gold.sum() / gold.sum())
                    if gold.sum()
                    else None
                ),
                "selective_risk": (
                    float(false_accept.sum() / accepted.sum())
                    if accepted.sum()
                    else None
                ),
                "error_acceptance_rate": (
                    float(false_accept.sum() / accepted.sum())
                    if accepted.sum()
                    else None
                ),
                "abstained_gold_fields": int((gold & ~accepted).sum()),
            }
        )
    return results
