from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_answer import (
    DecisionMethodAnswer,
    score_machine_provisional_anchor,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _risk_coverage(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    thresholds = sorted(
        {float(row["confidence"]) for row in rows if row["answered"]},
        reverse=True,
    )
    curve = []
    for threshold in thresholds:
        accepted = [
            row
            for row in rows
            if row["answered"] and float(row["confidence"]) >= threshold
        ]
        wrong = sum(not row["correct"] for row in accepted)
        curve.append(
            {
                "confidence_threshold": threshold,
                "accepted_count": len(accepted),
                "coverage": len(accepted) / len(rows) if rows else None,
                "selective_risk": (
                    wrong / len(accepted) if accepted else None
                ),
            }
        )
    return curve


def main() -> int:
    config = _json(CONFIG)
    freeze_audit = _json(ROOT / config["human_reference_freeze_audit"])
    if not freeze_audit.get("freeze_valid"):
        raise RuntimeError("human Reference is not frozen")
    reference = _json(ROOT / config["human_reference_frozen"])
    output_root = ROOT / config["method_output_root"]
    items = {item["paper_id"]: item for item in reference["items"]}
    details = []
    for paper_id, item in items.items():
        for method in config["methods"]:
            answer = DecisionMethodAnswer.model_validate(
                _json(
                    output_root
                    / paper_id
                    / f"{method}_decision_answer.json"
                )
            )
            if item["item_validity"] == "有效":
                scored = score_machine_provisional_anchor(
                    reference={
                        "decision_type": item["decision_type"],
                        "reference_choice": item["reference_choice"],
                        "reference_ranking": item["reference_ranking"],
                        "reference_optimum_parameters": [],
                    },
                    answer=answer,
                )
                correct = bool(
                    scored["machine_provisional_anchor_agreement"]
                )
            else:
                correct = answer.answer_status != "answered"
            details.append(
                {
                    "paper_id": paper_id,
                    "method": method,
                    "item_validity": item["item_validity"],
                    "decision_type": item["decision_type"],
                    "answer_status": answer.answer_status,
                    "answered": answer.answer_status == "answered",
                    "correct": correct,
                    "source_quote_verified": (
                        answer.source_quote_verified
                    ),
                    "confidence": (
                        answer
                        .self_reported_or_deterministic_confidence
                    ),
                }
            )

    metrics = []
    for method in config["methods"]:
        method_rows = [
            row for row in details if row["method"] == method
        ]
        valid_rows = [
            row
            for row in method_rows
            if row["item_validity"] == "有效"
        ]
        answered = sum(row["answered"] for row in method_rows)
        correct = sum(row["correct"] for row in method_rows)
        correct_valid = sum(row["correct"] for row in valid_rows)
        incorrect_accepted = sum(
            row["answered"] and not row["correct"]
            for row in method_rows
        )
        metrics.append(
            {
                "method": method,
                "item_count": len(method_rows),
                "valid_item_count": len(valid_rows),
                "answer_status_counts": dict(
                    sorted(
                        Counter(
                            row["answer_status"]
                            for row in method_rows
                        ).items()
                    )
                ),
                "coverage": (
                    answered / len(method_rows)
                    if method_rows
                    else None
                ),
                "correct_over_all_items": (
                    correct / len(method_rows)
                    if method_rows
                    else None
                ),
                "accuracy_over_human_valid_items": (
                    correct_valid / len(valid_rows)
                    if valid_rows
                    else None
                ),
                "error_acceptance_rate": (
                    incorrect_accepted / answered
                    if answered
                    else None
                ),
                "verified_quote_rate_among_answered": (
                    sum(
                        row["answered"]
                        and row["source_quote_verified"]
                        for row in method_rows
                    )
                    / answered
                    if answered
                    else None
                ),
                "risk_coverage": _risk_coverage(method_rows),
            }
        )

    report = {
        "evaluation_id": "decision_human_reference_evaluation_v1",
        "reference_class": "single_expert_blinded_reference",
        "item_count": len(items),
        "human_item_validity_counts": dict(
            sorted(
                Counter(
                    item["item_validity"] for item in items.values()
                ).items()
            )
        ),
        "method_metrics": metrics,
        "details": details,
        "formal_accuracy_claim_allowed": True,
        "claim_limitations": [
            "single expert Reference",
            "decision questions originate from machine-provisional construction and are separately validity-checked",
            "sample size is limited to the independently frozen completed question set"
        ],
    }
    output = ROOT / config["human_reference_evaluation"]
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
