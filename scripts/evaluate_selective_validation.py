from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.selective_validation import (
    evaluate_selective_validation,
    load_selective_validation_rows,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate unsafe acceptance, accepted-claim precision, coverage, "
            "risk-coverage and error-penalized utility across Agent baselines."
        )
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--evaluation-id", required=True)
    parser.add_argument(
        "--incorrect-accept-penalties",
        default="2,5,10",
    )
    args = parser.parse_args()
    penalties = tuple(
        float(value)
        for value in args.incorrect_accept_penalties.split(",")
        if value.strip()
    )
    rows = load_selective_validation_rows(ROOT / args.input)
    result = evaluate_selective_validation(
        rows,
        evaluation_id=args.evaluation_id,
        incorrect_accept_penalties=penalties,
    )
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            result.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            result.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.status == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
