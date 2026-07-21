from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.claim_validation import (
    run_readiness_perturbation_suite,
    score_outcome_against_anchor,
)
from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    ReportedOutcome,
    assess_claim_readiness,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Validate one evidence-linked claim through readiness gates, "
            "controlled perturbations and an optional frozen outcome anchor."
        )
    )
    parser.add_argument("--claim", required=True)
    parser.add_argument("--reference-outcome")
    parser.add_argument("--output", required=True)
    parser.add_argument("--absolute-tolerance", type=float, default=1e-6)
    parser.add_argument("--relative-tolerance", type=float, default=0.05)
    args = parser.parse_args()

    claim = ClaimReadinessInput.model_validate_json(
        Path(args.claim).read_text(encoding="utf-8")
    )
    readiness = assess_claim_readiness(claim)
    perturbations = (
        run_readiness_perturbation_suite(claim)
        if readiness.accepted_for_reconstruction
        else None
    )
    anchor_score = None
    if args.reference_outcome and claim.reported_outcome is not None:
        reference = ReportedOutcome.model_validate_json(
            Path(args.reference_outcome).read_text(encoding="utf-8")
        )
        anchor_score = score_outcome_against_anchor(
            claim.reported_outcome,
            reference,
            absolute_tolerance=args.absolute_tolerance,
            relative_tolerance=args.relative_tolerance,
        )
    result = {
        "readiness": readiness.model_dump(mode="json"),
        "controlled_perturbations": (
            perturbations.model_dump(mode="json")
            if perturbations
            else None
        ),
        "anchor_score": (
            anchor_score.model_dump(mode="json")
            if anchor_score
            else None
        ),
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
