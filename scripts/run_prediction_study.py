from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.prediction_study import (
    fit_and_evaluate,
    learning_curve_by_paper,
    validate_prediction_table,
)


ALGORITHMS = [
    "dummy_median",
    "ridge",
    "random_forest",
    "extra_trees",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate extraction-derived training datasets on one frozen "
            "human-Gold sealed test set."
        )
    )
    parser.add_argument(
        "--condition",
        action="append",
        default=[],
        help="NAME=CSV; repeat for each training-data condition",
    )
    parser.add_argument("--gold-test", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--algorithms",
        nargs="+",
        choices=ALGORITHMS,
        default=ALGORITHMS,
    )
    parser.add_argument("--learning-repeats", type=int, default=5)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    conditions = {}
    for item in args.condition:
        name, separator, path = item.partition("=")
        if not separator:
            raise ValueError("--condition must use NAME=CSV")
        conditions[name] = Path(path)
    if not conditions or not args.gold_test.exists():
        report = {
            "status": "blocked_pending_extracted_datasets_and_gold_test",
            "conditions": {
                name: str(path) for name, path in conditions.items()
            },
            "gold_test": str(args.gold_test),
        }
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "prediction_study_audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    gold_test = pd.read_csv(args.gold_test)
    gold_issues = validate_prediction_table(gold_test)
    results = []
    curves = []
    input_audit = {
        "gold_test": {
            "path": str(args.gold_test),
            "rows": len(gold_test),
            "papers": gold_test["paper_id"].nunique(),
            "issues": [issue.__dict__ for issue in gold_issues],
        },
        "conditions": {},
    }
    errors = [issue for issue in gold_issues if issue.severity == "error"]
    for name, path in conditions.items():
        frame = pd.read_csv(path)
        issues = validate_prediction_table(frame)
        errors.extend(issue for issue in issues if issue.severity == "error")
        input_audit["conditions"][name] = {
            "path": str(path),
            "rows": len(frame),
            "papers": frame["paper_id"].nunique(),
            "issues": [issue.__dict__ for issue in issues],
        }
        train = (
            frame[frame["split"] == "train"]
            if "split" in frame.columns
            else frame
        )
        for algorithm in args.algorithms:
            result = fit_and_evaluate(
                train,
                gold_test,
                algorithm=algorithm,
            )
            result["condition"] = name
            results.append(result)
        paper_counts = [10, 25, 50, 100, 150, 210]
        for algorithm in args.algorithms:
            for row in learning_curve_by_paper(
                train,
                gold_test,
                algorithm=algorithm,
                paper_counts=paper_counts,
                repeats=args.learning_repeats,
            ):
                row["condition"] = name
                curves.append(row)
    report = {
        "status": "complete" if not errors else "failed_input_validation",
        "claim_scope": "cementitious_downstream_utility_only",
        "cross_task_utility_established": False,
        "input_audit": input_audit,
        "model_results": results,
        "learning_curves": curves,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "prediction_study_results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if results:
        pd.DataFrame(
            [
                {
                    key: value
                    for key, value in result.items()
                    if key != "predictions"
                }
                for result in results
            ]
        ).to_csv(args.output_dir / "model_metrics.csv", index=False)
    if curves:
        pd.DataFrame(curves).to_csv(
            args.output_dir / "learning_curves.csv",
            index=False,
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
