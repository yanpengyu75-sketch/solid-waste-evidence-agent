from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.formal_cementitious import (
    assert_frozen_pipeline,
)
from solid_waste_lci_agent.prediction_study import (
    cross_validated_learning_curve_by_paper,
    validate_prediction_table,
)
from solid_waste_lci_agent.sample_size_planning import (
    find_learning_curve_plateau,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = (
    ROOT
    / "results/cementitious_formal_candidates/assembled_datasets"
    / "full_agent_model_ready_features.csv"
)
DEFAULT_CONFIG = ROOT / "configs/cementitious_learning_curve_v1.json"
DEFAULT_OUTPUT = (
    ROOT / "results/cementitious_formal_candidates/learning_curve"
)
MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "formal_cementitious_candidate_manifest.csv"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Estimate paper-grouped learning stability from machine-extracted "
            "candidate rows. This is not formal Gold-test performance."
        )
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def _paper_counts(total_papers: int, test_fraction: float) -> list[int]:
    test_papers = max(2, math.ceil(total_papers * test_fraction))
    maximum = max(0, total_papers - test_papers)
    candidates = [2, 3, 5, 8, 12, 16, 24, 32, 48, 64, 80]
    counts = [count for count in candidates if count <= maximum]
    if maximum >= 2 and maximum not in counts:
        counts.append(maximum)
    return sorted(set(counts))


def main() -> int:
    args = parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(MANIFEST)
    frozen_commits = set(manifest["frozen_code_commit"].dropna())
    if len(frozen_commits) != 1:
        raise ValueError("candidate manifest has multiple frozen commits")
    assert_frozen_pipeline(
        root=ROOT,
        commit=next(iter(frozen_commits)),
    )
    if not args.input.exists() or args.input.stat().st_size == 0:
        report = {
            "status": "insufficient_papers_for_learning_curve",
            "reason": "machine_candidate_dataset_missing_or_empty",
            "formal_predictive_validation": False,
        }
        (args.output_dir / "learning_curve_audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    frame = pd.read_csv(args.input)
    issues = validate_prediction_table(frame)
    errors = [issue.__dict__ for issue in issues if issue.severity == "error"]
    total_papers = frame["paper_id"].nunique()
    total_rows = len(frame)
    minimum_papers = int(
        config["minimum_curve_requirements"]["model_ready_papers"]
    )
    if errors or total_papers < minimum_papers:
        report = {
            "status": "insufficient_papers_for_learning_curve",
            "model_ready_rows": total_rows,
            "model_ready_papers": total_papers,
            "required_model_ready_papers": minimum_papers,
            "input_errors": errors,
            "formal_predictive_validation": False,
        }
        (args.output_dir / "learning_curve_audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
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
        args.output_dir / "exploratory_learning_curves.csv",
        index=False,
    )
    plateau_rows = []
    non_dummy = [
        algorithm
        for algorithm in config["algorithms"]
        if algorithm != "dummy_median"
    ]
    for tolerance in config["plateau_scenarios"][
        "mae_improvement_tolerance_mpa"
    ]:
        for algorithm in non_dummy:
            points = [
                row
                for row in curves
                if row["algorithm"] == algorithm
            ]
            plateau = find_learning_curve_plateau(
                points,
                metric="mae_mean_mpa",
                practical_tolerance=float(tolerance),
                consecutive_intervals=int(
                    config["plateau_scenarios"][
                        "consecutive_intervals"
                    ]
                ),
            )
            plateau_rows.append(
                {
                    "algorithm": algorithm,
                    "tolerance_mpa": float(tolerance),
                    **plateau,
                }
            )
    pd.DataFrame(plateau_rows).to_csv(
        args.output_dir / "plateau_scenarios.csv",
        index=False,
    )
    tolerance_recommendations = []
    minimum_agreement = int(
        config["plateau_scenarios"][
            "minimum_non_dummy_algorithms_agreeing"
        ]
    )
    for tolerance in config["plateau_scenarios"][
        "mae_improvement_tolerance_mpa"
    ]:
        stable = [
            row
            for row in plateau_rows
            if row["tolerance_mpa"] == float(tolerance)
            and row.get("stable")
        ]
        recommendation = (
            max(int(row["recommended_train_papers"]) for row in stable)
            if len(stable) >= minimum_agreement
            else None
        )
        tolerance_recommendations.append(
            {
                "tolerance_mpa": float(tolerance),
                "agreeing_algorithms": len(stable),
                "minimum_agreement": minimum_agreement,
                "recommended_model_ready_training_papers": recommendation,
            }
        )
    report = {
        "status": "exploratory_candidate_learning_curve_complete",
        "formal_predictive_validation": False,
        "extraction_accuracy_validated": False,
        "model_ready_rows": total_rows,
        "model_ready_papers": total_papers,
        "paper_counts": counts,
        "algorithms": config["algorithms"],
        "tolerance_recommendations": tolerance_recommendations,
        "claim_boundary": config["claim_boundary"],
        "next_action": (
            "Run the next frozen rank batch if no practically relevant "
            "tolerance reaches multi-algorithm plateau; otherwise reserve "
            "a separate human-Gold sealed test before formal validation."
        ),
    }
    (args.output_dir / "learning_curve_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
