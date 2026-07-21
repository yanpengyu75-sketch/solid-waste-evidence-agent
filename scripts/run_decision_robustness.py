from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.decision_robustness import (
    DecisionRobustnessSpec,
    run_decision_robustness,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Stress-test a reported route decision using hash-frozen "
            "alternative coefficients and pre-registered stressor ranges."
        )
    )
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    spec = DecisionRobustnessSpec.model_validate_json(
        (ROOT / args.spec).read_text(encoding="utf-8")
    )
    result = run_decision_robustness(spec, root=ROOT)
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
    return 0 if result.status == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
