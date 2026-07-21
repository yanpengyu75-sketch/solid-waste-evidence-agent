from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.sample_size_planning import (
    assess_learning_curve_stability,
)


ROOT = Path(__file__).resolve().parents[1]
CURVES = ROOT / "results/cementitious_unseen_v2/learning_curve/exploratory_learning_curves.csv"
YIELD = ROOT / "results/cementitious_unseen_v2/assembled_datasets/observed_yield_sample_size_scenarios.csv"
OUTPUT = ROOT / "results/cementitious_unseen_v2/learning_curve/sample_size_decision_audit.json"


def main() -> int:
    curves = pd.read_csv(CURVES)
    yield_rows = pd.read_csv(YIELD)
    maximum = int(curves["train_papers"].max())
    final = curves[curves["train_papers"] == maximum].set_index(
        "algorithm"
    )
    dummy_mae = float(final.loc["dummy_median", "mae_mean_mpa"])
    non_dummy = [
        algorithm
        for algorithm in final.index
        if algorithm != "dummy_median"
    ]
    signal = {
        algorithm: {
            "final_mae_mpa": float(
                final.loc[algorithm, "mae_mean_mpa"]
            ),
            "dummy_final_mae_mpa": dummy_mae,
            "beats_dummy": bool(
                final.loc[algorithm, "mae_mean_mpa"] < dummy_mae
            ),
            "mae_difference_vs_dummy_mpa": float(
                final.loc[algorithm, "mae_mean_mpa"] - dummy_mae
            ),
        }
        for algorithm in non_dummy
    }
    tail_checks = {}
    for tolerance in (0.5, 1.0, 2.0):
        tail_checks[str(tolerance)] = {
            algorithm: assess_learning_curve_stability(
                curves[curves["algorithm"] == algorithm].to_dict(
                    orient="records"
                ),
                metric="mae_mean_mpa",
                practical_tolerance=tolerance,
                consecutive_intervals=2,
            )
            for algorithm in non_dummy
        }
    current_papers = 20
    next_checkpoint = 40
    scenario = yield_rows[
        yield_rows["target_model_ready_papers"] == next_checkpoint
    ].iloc[0]
    any_signal = any(item["beats_dummy"] for item in signal.values())
    report = {
        "status": "final_sample_size_not_determined",
        "post_result_diagnostic": True,
        "why_post_result_diagnostic": (
            "The original first-local-plateau rule can label an early flat "
            "window even when later errors worsen. This audit therefore does "
            "not replace the frozen output; it prevents that local plateau "
            "from being used as a sample-size claim."
        ),
        "current_model_ready_papers": current_papers,
        "maximum_training_papers_evaluated": maximum,
        "final_dummy_mae_mpa": dummy_mae,
        "non_dummy_final_signal": signal,
        "any_non_dummy_algorithm_beats_dummy_at_largest_size": any_signal,
        "tail_stability_checks": tail_checks,
        "final_sample_size_recommendation": None,
        "next_sequential_checkpoint_model_ready_papers": next_checkpoint,
        "checkpoint_rationale": (
            "Doubling the current independent-paper count permits learning "
            "curve points near 24 and 32 training papers with a larger "
            "paper-level holdout. It is a reevaluation checkpoint, not a "
            "final required sample size."
        ),
        "candidate_pdf_requirement_for_checkpoint": {
            "point_yield": int(
                scenario["candidate_pdfs_at_point_yield"]
            ),
            "lower_yield_bound": int(
                scenario["candidate_pdfs_at_lower_yield_bound"]
            ),
            "upper_yield_bound": int(
                scenario["candidate_pdfs_at_upper_yield_bound"]
            ),
            "additional_from_current_143_at_point_yield": int(
                scenario["candidate_pdfs_at_point_yield"] - 143
            ),
        },
        "interpretation": (
            "The present machine-extracted dataset does not yet show robust "
            "out-of-paper predictive signal: no non-dummy model beats the "
            "median baseline at the largest evaluated training size. More "
            "papers alone may not solve this; field harmonization and later "
            "human-Gold correction remain necessary."
        ),
    }
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
