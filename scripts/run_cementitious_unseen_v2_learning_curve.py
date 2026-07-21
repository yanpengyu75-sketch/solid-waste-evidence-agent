from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.formal_cementitious import assert_frozen_pipeline
from solid_waste_lci_agent.prediction_study import (
    cross_validated_learning_curve_by_paper,
    validate_prediction_table,
)
from solid_waste_lci_agent.sample_size_planning import (
    find_learning_curve_plateau,
)


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "results/cementitious_unseen_v2/assembled_datasets/full_agent_model_ready_features.csv"
OUTPUT = ROOT / "results/cementitious_unseen_v2/learning_curve"
MANIFEST = ROOT / "data/corpus/discovery/cementitious_v2/cementitious_unseen_v2_manifest.csv"
CONFIG = ROOT / "configs/cementitious_learning_curve_unseen_v2.json"


def _paper_counts(total_papers: int, test_fraction: float) -> list[int]:
    test_papers = max(2, math.ceil(total_papers * test_fraction))
    maximum = max(0, total_papers - test_papers)
    candidates = [2, 3, 5, 8, 12, 16, 24, 32, 48, 64, 80]
    counts = [count for count in candidates if count <= maximum]
    if maximum >= 2 and maximum not in counts:
        counts.append(maximum)
    return sorted(set(counts))


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    manifest = pd.read_csv(MANIFEST)
    commits = set(manifest["frozen_code_commit"].dropna())
    if len(commits) != 1:
        raise ValueError("unseen manifest has multiple frozen commits")
    assert_frozen_pipeline(root=ROOT, commit=next(iter(commits)))
    frame = pd.read_csv(INPUT)
    errors = [
        issue.__dict__
        for issue in validate_prediction_table(frame)
        if issue.severity == "error"
    ]
    total_papers = frame["paper_id"].nunique()
    minimum = int(
        config["minimum_curve_requirements"]["model_ready_papers"]
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if errors or total_papers < minimum:
        audit = {
            "status": "blocked_invalid_or_insufficient_machine_dataset",
            "model_ready_papers": total_papers,
            "required_model_ready_papers": minimum,
            "prediction_table_errors": errors,
            "formal_predictive_validation": False,
        }
        (OUTPUT / "learning_curve_audit.json").write_text(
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
        OUTPUT / "exploratory_learning_curves.csv",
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
            plateau_rows.append(
                {
                    "algorithm": algorithm,
                    "tolerance_mpa": float(tolerance),
                    **find_learning_curve_plateau(
                        [
                            row
                            for row in curves
                            if row["algorithm"] == algorithm
                        ],
                        metric="mae_mean_mpa",
                        practical_tolerance=float(tolerance),
                        consecutive_intervals=int(
                            config["plateau_scenarios"][
                                "consecutive_intervals"
                            ]
                        ),
                    ),
                }
            )
    pd.DataFrame(plateau_rows).to_csv(
        OUTPUT / "plateau_scenarios.csv",
        index=False,
    )
    minimum_agreement = int(
        config["plateau_scenarios"][
            "minimum_non_dummy_algorithms_agreeing"
        ]
    )
    recommendations = []
    for tolerance in config["plateau_scenarios"][
        "mae_improvement_tolerance_mpa"
    ]:
        stable = [
            row
            for row in plateau_rows
            if row["tolerance_mpa"] == float(tolerance)
            and row.get("stable")
        ]
        recommendations.append(
            {
                "tolerance_mpa": float(tolerance),
                "agreeing_algorithms": len(stable),
                "minimum_agreement": minimum_agreement,
                "recommended_model_ready_training_papers": (
                    max(
                        int(row["recommended_train_papers"])
                        for row in stable
                    )
                    if len(stable) >= minimum_agreement
                    else None
                ),
            }
        )
    audit = {
        "status": "unseen_machine_candidate_learning_curve_complete",
        "formal_predictive_validation": False,
        "extraction_accuracy_validated": False,
        "model_ready_rows": len(frame),
        "model_ready_papers": total_papers,
        "paper_counts": counts,
        "algorithms": config["algorithms"],
        "tolerance_recommendations": recommendations,
        "claim_boundary": config["claim_boundary"],
    }
    (OUTPUT / "learning_curve_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
