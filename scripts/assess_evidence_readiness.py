from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    assess_claim_readiness,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Apply the deterministic evidence-readiness gate to a "
            "paper-claim JSON artifact."
        )
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    claim = ClaimReadinessInput.model_validate_json(
        Path(args.input).read_text(encoding="utf-8")
    )
    result = assess_claim_readiness(claim)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            result.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
