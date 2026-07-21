from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PROGRESS = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_progress_audit.json"
)
DIAGNOSTIC = (
    ROOT
    / "results/evidence_readiness_v3"
    / "partial_reference_diagnostic.json"
)
FINAL_GATE = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_final_gate.json"
)
EVALUATION = (
    ROOT
    / "results/evidence_readiness_v3"
    / "single_expert_reference_audit.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "paper_claim_gate.json"
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_claim_gate(root: Path = ROOT) -> dict[str, Any]:
    progress = _json(PROGRESS)
    diagnostic = _json(DIAGNOSTIC)
    final_gate = _json(FINAL_GATE) if FINAL_GATE.exists() else {}
    evaluation = _json(EVALUATION) if EVALUATION.exists() else {}
    exploratory_complete = bool(
        final_gate.get("status")
        == "frozen_exploratory_evaluation_complete"
        and final_gate.get("evaluation_metrics_generated") is True
    )
    diagnostic_rates = {
        method["method"]: {
            "equivalent_correct_per_100": method[
                "equivalent_correct_per_100"
            ],
            "equivalent_unsafe_answers_per_100_answered": method[
                "equivalent_unsafe_answers_per_100_answered"
            ],
        }
        for method in diagnostic["methods"]
    }
    exploratory_metrics = {
        method["method"]: {
            "item_count": method["item_count"],
            "explicit_reference_count": method[
                "explicit_reference_count"
            ],
            "primary_value_accuracy_on_explicit_references": method[
                "primary_value_accuracy_on_explicit_references"
            ],
            "unsafe_answer_fraction": method["unsafe_answer_fraction"],
            "answer_coverage": method["answer_coverage"],
        }
        for method in evaluation.get("methods", [])
    }
    return {
        "gate_id": "paper_claim_gate_v1",
        "generated_at": "2026-07-20",
        "reference_progress": {
            "completed": progress["completed_reference_rows"],
            "expected": progress["expected_reference_rows"],
            "remaining": progress["remaining_reference_rows"],
            "partial_checkpoint_valid": progress[
                "partial_checkpoint_valid"
            ],
            "formal_reference_freeze_valid": progress[
                "formal_reference_freeze_valid"
            ],
        },
        "claims": [
            {
                "claim_id": "sealed_cross_process_execution",
                "allowed": True,
                "allowed_wording": (
                    "The frozen Agent and paired baselines were executed on "
                    "33 question-conditioned papers spanning six process "
                    "families."
                ),
                "scope": "execution_and_reproducibility_only",
            },
            {
                "claim_id": "partial_diagnostic_rates",
                "allowed": True,
                "allowed_wording": (
                    "In the first completed 10-reference checkpoint, nine "
                    "explicit-answer cases yielded normalized diagnostic "
                    "rates of 88.9, 77.8 and 33.3 correct answers per 100 for "
                    "the Agent, Direct LLM and keyword rule, respectively."
                ),
                "required_qualifier": (
                    "Diagnostic only; not a 100-paper sample and not a formal "
                    "performance estimate."
                ),
                "values": diagnostic_rates,
            },
            {
                "claim_id": "formal_accuracy_superiority",
                "allowed": False,
                "blocked_reason": (
                    "The 20-reference subset was frozen after the first "
                    "10-row diagnostic checkpoint had been inspected and "
                    "was not powered as a confirmatory superiority test."
                ),
            },
            {
                "claim_id": "frozen_exploratory_accuracy",
                "allowed": exploratory_complete,
                "allowed_wording": (
                    "Descriptive method accuracy was estimated on a fixed "
                    "20-paper post-checkpoint reference subset."
                    if exploratory_complete
                    else None
                ),
                "blocked_reason": (
                    None
                    if exploratory_complete
                    else "The frozen 20-reference evaluation is incomplete."
                ),
                "required_qualifier": (
                    "Exploratory descriptive estimate; not a prospectively "
                    "powered test of method superiority."
                ),
                "values": exploratory_metrics,
            },
            {
                "claim_id": "frozen_exploratory_error_acceptance",
                "allowed": exploratory_complete,
                "blocked_reason": (
                    None
                    if exploratory_complete
                    else "The frozen 20-reference evaluation is incomplete."
                ),
                "required_qualifier": (
                    "Restricted to the fixed 20-paper subset and reported "
                    "descriptively."
                ),
                "values": exploratory_metrics,
            },
            {
                "claim_id": "frozen_exploratory_risk_coverage",
                "allowed": bool(
                    final_gate.get(
                        "descriptive_risk_coverage_claim_allowed",
                        False,
                    )
                ),
                "blocked_reason": (
                    None
                    if final_gate.get(
                        "descriptive_risk_coverage_claim_allowed",
                        False,
                    )
                    else (
                        "Risk-coverage is not estimable from the available "
                        "definitive reconstruction-state references."
                    )
                ),
                "required_qualifier": (
                    "Exploratory selective-risk analysis; the effective "
                    "sample is limited to non-uncertain reconstruction-state "
                    "references."
                ),
            },
            {
                "claim_id": "formal_error_acceptance",
                "allowed": False,
                "blocked_reason": (
                    "Only a post-checkpoint exploratory 20-paper estimate is "
                    "available."
                ),
            },
            {
                "claim_id": "formal_risk_coverage",
                "allowed": False,
                "blocked_reason": (
                    "Only exploratory selective-risk analysis on the fixed "
                    "20-paper subset is available."
                ),
            },
            {
                "claim_id": "universal_solid_waste_generalization",
                "allowed": False,
                "blocked_reason": (
                    "The benchmark covers six process families and one "
                    "frozen question per paper; it cannot establish universal "
                    "coverage of all solid-waste processes."
                ),
            },
            {
                "claim_id": "synthetic_decision_preservation_accuracy",
                "allowed": False,
                "blocked_reason": (
                    "Decision-preservation simulation artifacts are labelled "
                    "synthetic_only, not_empirical and not_for_paper_claim. "
                    "They validate evaluator arithmetic only."
                ),
            },
        ],
        "paper_status": (
            "exploratory_results_ready"
            if exploratory_complete
            else "methods_and_diagnostic_results_only"
        ),
        "claim_boundary": (
            "This gate permits descriptive reporting for the frozen "
            "20-paper exploratory subset while blocking confirmatory "
            "superiority and universal solid-waste generalization claims."
        ),
    }


def main() -> int:
    report = build_claim_gate()
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
