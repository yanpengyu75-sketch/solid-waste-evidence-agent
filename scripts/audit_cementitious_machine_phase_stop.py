from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.prediction_study import feature_columns


ROOT = Path(__file__).resolve().parents[1]
CHECKPOINTS = [
    {
        "name": "unseen_v2",
        "assembly": ROOT / (
            "results/cementitious_unseen_v2/assembled_datasets/"
            "assembly_audit.json"
        ),
        "learning": ROOT / (
            "results/cementitious_unseen_v2/learning_curve/"
            "sample_size_decision_audit.json"
        ),
    },
    {
        "name": "checkpoint_v3",
        "assembly": ROOT / (
            "results/cementitious_checkpoint_v3/combined_datasets/"
            "assembly_audit.json"
        ),
        "learning": ROOT / (
            "results/cementitious_checkpoint_v3/learning_curve/"
            "learning_curve_audit.json"
        ),
    },
    {
        "name": "checkpoint_v4",
        "assembly": ROOT / (
            "results/cementitious_checkpoint_v4/combined_datasets/"
            "assembly_audit.json"
        ),
        "learning": ROOT / (
            "results/cementitious_checkpoint_v4/learning_curve/"
            "learning_curve_audit.json"
        ),
    },
]
FEATURES = ROOT / (
    "results/cementitious_checkpoint_v4/combined_datasets/"
    "combined_agent_model_ready_features.csv"
)
OUTPUT = ROOT / (
    "results/cementitious_checkpoint_v4/"
    "machine_phase_stopping_audit.json"
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _learning_summary(name: str, audit: dict) -> dict:
    if name == "unseen_v2":
        signal = audit["non_dummy_final_signal"]
        return {
            "maximum_training_papers": audit[
                "maximum_training_papers_evaluated"
            ],
            "dummy_mae_mpa": audit["final_dummy_mae_mpa"],
            "non_dummy": {
                algorithm: {
                    "mae_mpa": row["final_mae_mpa"],
                    "beats_dummy": row["beats_dummy"],
                    "difference_vs_dummy_mpa": row[
                        "mae_difference_vs_dummy_mpa"
                    ],
                }
                for algorithm, row in signal.items()
            },
            "any_non_dummy_beats_dummy": audit[
                "any_non_dummy_algorithm_beats_dummy_at_largest_size"
            ],
        }
    signal = audit["final_non_dummy_signal"]
    dummy = float(audit["final_dummy_mae_mpa"])
    return {
        "maximum_training_papers": audit["maximum_training_papers"],
        "dummy_mae_mpa": dummy,
        "non_dummy": {
            algorithm: {
                "mae_mpa": row["mae_mean_mpa"],
                "beats_dummy": row["beats_dummy"],
                "difference_vs_dummy_mpa": (
                    float(row["mae_mean_mpa"]) - dummy
                ),
            }
            for algorithm, row in signal.items()
        },
        "any_non_dummy_beats_dummy": audit[
            "any_non_dummy_beats_dummy_at_largest_size"
        ],
        "any_stable_non_dummy_signal": audit[
            "any_stable_non_dummy_signal"
        ],
    }


def _feature_support(frame: pd.DataFrame) -> dict:
    features = feature_columns(frame)
    paper_support = {}
    for column in features:
        support = int(
            frame.loc[frame[column].notna(), "paper_id"].nunique()
        )
        paper_support[column] = support
    component = {
        key: value
        for key, value in paper_support.items()
        if key.startswith("component_")
    }
    role = {
        key: value
        for key, value in paper_support.items()
        if key.startswith("role_")
    }
    return {
        "feature_columns": len(features),
        "component_specific_feature_columns": len(component),
        "role_aggregated_feature_columns": len(role),
        "features_supported_by_fewer_than_5_papers": sum(
            value < 5 for value in paper_support.values()
        ),
        "component_features_supported_by_fewer_than_5_papers": sum(
            value < 5 for value in component.values()
        ),
        "role_features_supported_by_fewer_than_5_papers": sum(
            value < 5 for value in role.values()
        ),
        "median_paper_support_all_features": float(
            pd.Series(list(paper_support.values())).median()
        ),
        "highest_support_features": [
            {"feature": key, "papers": value}
            for key, value in sorted(
                paper_support.items(),
                key=lambda item: (-item[1], item[0]),
            )[:15]
        ],
    }


def main() -> int:
    checkpoints = []
    for item in CHECKPOINTS:
        assembly = _load(item["assembly"])
        learning = _load(item["learning"])
        checkpoints.append(
            {
                "checkpoint": item["name"],
                "candidate_papers": assembly["candidate_papers"],
                "model_ready_papers": assembly["model_ready_papers"],
                "model_ready_rows": assembly["model_ready_rows"],
                "model_ready_paper_yield": assembly[
                    "model_ready_paper_yield"
                ],
                "learning": _learning_summary(item["name"], learning),
            }
        )
    frame = pd.read_csv(FEATURES)
    no_signal_at_every_checkpoint = all(
        not row["learning"]["any_non_dummy_beats_dummy"]
        for row in checkpoints
    )
    latest = checkpoints[-1]
    report = {
        "status": (
            "automatic_machine_only_accrual_stopped_pending_gold"
            if no_signal_at_every_checkpoint
            else "machine_signal_detected_requires_confirmation"
        ),
        "post_result_diagnostic": True,
        "formal_sample_size_recommendation": None,
        "sample_size_status": (
            "not_identifiable_from_uncorrected_machine_data"
            if no_signal_at_every_checkpoint
            else "candidate_range_requires_gold_confirmation"
        ),
        "checkpoints": checkpoints,
        "latest_cumulative_dataset": {
            "candidate_papers": latest["candidate_papers"],
            "model_ready_papers": latest["model_ready_papers"],
            "model_ready_rows": latest["model_ready_rows"],
            "yield": latest["model_ready_paper_yield"],
        },
        "feature_support": _feature_support(frame),
        "stopping_reason": (
            "Across three sequential frozen checkpoints, no non-dummy "
            "algorithm beat the median baseline at the largest paper-grouped "
            "training size. Expanding from 20 to 42 and then 50 model-ready "
            "papers did not reveal stable cross-paper signal. Continuing to "
            "download and process papers would therefore confound sample-size "
            "accrual with unresolved extraction error, unit/basis variation "
            "and sparse paper-specific component features."
        ),
        "next_required_stage": [
            "freeze a metadata-only random Gold sample without consulting agent outputs",
            "perform single-expert blinded field and evidence annotation",
            "score extraction correctness, abstention and evidence support",
            "construct a Gold-corrected harmonized prediction table",
            "rerun the same paper-grouped algorithms and learning curve",
            "determine the final corpus size only from the corrected-data curve and uncertainty",
        ],
        "claim_boundary": (
            "The completed machine phase establishes corpus yield, abstention "
            "behavior and a negative exploratory downstream result. It does "
            "not establish extraction accuracy, predictive utility or "
            "generic solid-waste generalization."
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
