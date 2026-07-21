from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.prediction_study import (
    cross_validated_learning_curve_by_paper,
    validate_prediction_table,
)
from solid_waste_lci_agent.sample_size_planning import (
    assess_learning_curve_stability,
)


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / (
    "results/cementitious_checkpoint_v3/combined_datasets/"
    "combined_agent_model_ready_features.csv"
)
OUTPUT = ROOT / "results/cementitious_checkpoint_v3/learning_curve"
CONFIG = ROOT / "configs/cementitious_checkpoint_v3_learning_curve.json"


def _paper_counts(total_papers: int, test_fraction: float) -> list[int]:
    test_papers = max(4, math.ceil(total_papers * test_fraction))
    maximum = max(0, total_papers - test_papers)
    candidates = [2, 3, 5, 8, 12, 16, 24, 32, 40, 48, 64, 80]
    counts = [count for count in candidates if count <= maximum]
    if maximum >= 2 and maximum not in counts:
        counts.append(maximum)
    return sorted(set(counts))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default=str(INPUT.relative_to(ROOT)),
    )
    parser.add_argument(
        "--output-dir",
        default=str(OUTPUT.relative_to(ROOT)),
    )
    parser.add_argument(
        "--config",
        default=str(CONFIG.relative_to(ROOT)),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = (ROOT / args.input).resolve()
    output = (ROOT / args.output_dir).resolve()
    config_path = (ROOT / args.config).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    frame = pd.read_csv(input_path)
    errors = [
        issue.__dict__
        for issue in validate_prediction_table(frame)
        if issue.severity == "error"
    ]
    total_papers = frame["paper_id"].nunique()
    minimum = int(
        config["minimum_curve_requirements"]["model_ready_papers"]
    )
    output.mkdir(parents=True, exist_ok=True)
    if errors or total_papers < minimum:
        audit = {
            "status": "blocked_invalid_or_insufficient_machine_dataset",
            "model_ready_papers": total_papers,
            "required_model_ready_papers": minimum,
            "prediction_table_errors": errors,
            "final_sample_size_recommendation": None,
            "formal_predictive_validation": False,
        }
        (output / "learning_curve_audit.json").write_text(
            json.dumps(audit, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return 2
    counts = _paper_counts(total_papers, float(config["test_fraction"]))
    curves = []
    for algorithm in config["algorithms"]:
        curves.extend(
            cross_validated_learning_curve_by_paper(
                frame,
                algorithm=algorithm,
                paper_counts=counts,
                repeats=int(config["repeats"]),
                test_fraction=float(config["test_fraction"]),
            )
        )
    curve_frame = pd.DataFrame(curves)
    curve_frame.to_csv(
        output / "sequential_learning_curves.csv",
        index=False,
    )
    maximum = int(curve_frame["train_papers"].max())
    final = curve_frame[curve_frame["train_papers"] == maximum].set_index(
        "algorithm"
    )
    dummy_mae = float(final.loc["dummy_median", "mae_mean_mpa"])
    non_dummy = [
        algorithm
        for algorithm in config["algorithms"]
        if algorithm != "dummy_median"
    ]
    final_signal = {
        algorithm: {
            "mae_mean_mpa": float(final.loc[algorithm, "mae_mean_mpa"]),
            "beats_dummy": bool(
                final.loc[algorithm, "mae_mean_mpa"] < dummy_mae
            ),
        }
        for algorithm in non_dummy
    }
    stability = {
        str(tolerance): {
            algorithm: assess_learning_curve_stability(
                curve_frame[
                    curve_frame["algorithm"] == algorithm
                ].to_dict(orient="records"),
                metric="mae_mean_mpa",
                practical_tolerance=float(tolerance),
                consecutive_intervals=2,
            )
            for algorithm in non_dummy
        }
        for tolerance in config["tail_stability_tolerance_mpa"]
    }
    any_signal = any(row["beats_dummy"] for row in final_signal.values())
    any_stable_signal = any(
        final_signal[algorithm]["beats_dummy"]
        and any(
            stability[str(tolerance)][algorithm]["stable"]
            for tolerance in config["tail_stability_tolerance_mpa"]
        )
        for algorithm in non_dummy
    )
    audit = {
        "status": "sequential_machine_candidate_learning_curve_complete",
        "formal_predictive_validation": False,
        "extraction_accuracy_validated": False,
        "model_ready_rows": len(frame),
        "model_ready_papers": total_papers,
        "paper_counts": counts,
        "maximum_training_papers": maximum,
        "algorithms": config["algorithms"],
        "final_dummy_mae_mpa": dummy_mae,
        "final_non_dummy_signal": final_signal,
        "tail_stability": stability,
        "any_non_dummy_beats_dummy_at_largest_size": any_signal,
        "any_stable_non_dummy_signal": any_stable_signal,
        "final_sample_size_recommendation": None,
        "sample_size_status": (
            "continue_sequential_accrual"
            if not any_stable_signal
            else "candidate_plateau_requires_gold_confirmation"
        ),
        "claim_boundary": config["claim_boundary"],
    }
    (output / "learning_curve_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
