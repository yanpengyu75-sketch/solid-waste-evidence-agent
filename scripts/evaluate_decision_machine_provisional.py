from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from itertools import combinations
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


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normalised_choice(answer: DecisionMethodAnswer) -> str:
    if answer.ranking_items:
        return " > ".join(answer.ranking_items).casefold()
    if answer.optimum_parameters:
        return "; ".join(
            f"{item.name}={item.value} {item.unit or ''}".strip()
            for item in answer.optimum_parameters
        ).casefold()
    return str(answer.predicted_choice or "").strip().casefold()


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    freeze = _json(ROOT / config["agent_input_freeze_audit"])
    batch = _json(ROOT / config["method_batch_audit"])
    if _sha(manifest_path) != freeze[
        "agent_input_manifest_sha256"
    ]:
        raise RuntimeError("frozen input manifest hash mismatch")
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))

    output_root = ROOT / config["method_output_root"]
    packet_root = ROOT / config["question_packet_root"]
    details = []
    answers_by_paper: dict[str, dict[str, DecisionMethodAnswer]] = {}
    for row in rows:
        paper_id = row["paper_id"]
        reference = _json(
            packet_root / paper_id / "decision_question_packet.json"
        )
        answers_by_paper[paper_id] = {}
        for method in config["methods"]:
            answer = DecisionMethodAnswer.model_validate(
                _json(
                    output_root
                    / paper_id
                    / f"{method}_decision_answer.json"
                )
            )
            answers_by_paper[paper_id][method] = answer
            details.append(
                score_machine_provisional_anchor(
                    reference=reference,
                    answer=answer,
                )
            )

    method_metrics = []
    for method in config["methods"]:
        rows_for_method = [
            row for row in details if row["method"] == method
        ]
        answered = sum(row["answered"] for row in rows_for_method)
        agreements = sum(
            row["machine_provisional_anchor_agreement"]
            for row in rows_for_method
        )
        verified = sum(
            row["source_quote_verified"] and row["answered"]
            for row in rows_for_method
        )
        status_counts = Counter(
            row["answer_status"] for row in rows_for_method
        )
        method_metrics.append(
            {
                "method": method,
                "item_count": len(rows_for_method),
                "answer_status_counts": dict(
                    sorted(status_counts.items())
                ),
                "answer_coverage": (
                    answered / len(rows_for_method)
                    if rows_for_method
                    else None
                ),
                "abstention_or_review_rate": (
                    (len(rows_for_method) - answered)
                    / len(rows_for_method)
                    if rows_for_method
                    else None
                ),
                "verified_quote_rate_among_answered": (
                    verified / answered if answered else None
                ),
                "machine_provisional_anchor_agreement_count": (
                    agreements
                ),
                "machine_provisional_anchor_agreement_over_all": (
                    agreements / len(rows_for_method)
                    if rows_for_method
                    else None
                ),
                "machine_provisional_anchor_agreement_among_answered": (
                    agreements / answered if answered else None
                ),
                "reference_class": "machine_provisional_not_gold",
                "formal_accuracy_claim_allowed": False,
            }
        )

    disagreement_rows = []
    pair_counts = Counter()
    for paper_id, methods in answers_by_paper.items():
        for left, right in combinations(config["methods"], 2):
            left_answer = methods[left]
            right_answer = methods[right]
            both_answered = (
                left_answer.answer_status == "answered"
                and right_answer.answer_status == "answered"
            )
            disagree = bool(
                both_answered
                and _normalised_choice(left_answer)
                != _normalised_choice(right_answer)
            )
            pair = f"{left}_vs_{right}"
            pair_counts[f"{pair}:both_answered"] += int(both_answered)
            pair_counts[f"{pair}:disagree"] += int(disagree)
            disagreement_rows.append(
                {
                    "paper_id": paper_id,
                    "method_pair": pair,
                    "both_answered": both_answered,
                    "different_normalised_outputs": disagree,
                }
            )

    report = {
        "evaluation_id": "decision_machine_provisional_evaluation_v1",
        "generated_at": config["designed_at"],
        "artifact_class": "empirical_method_outputs_with_machine_provisional_reference",
        "reference_class": "machine_provisional_not_gold",
        "paper_count": len(rows),
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "method_metrics": method_metrics,
        "technical_exception_count": batch.get(
            "technical_exception_count",
            0,
        ),
        "technical_exceptions": batch.get(
            "technical_exceptions",
            [],
        ),
        "method_disagreement_counts": dict(sorted(pair_counts.items())),
        "details": details,
        "method_disagreements": disagreement_rows,
        "formal_accuracy_claim_allowed": False,
        "true_decision_correctness_established": False,
        "method_superiority_claim_allowed": False,
        "claim_boundary": config["claim_boundary"],
    }
    output = ROOT / config["machine_provisional_evaluation"]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
