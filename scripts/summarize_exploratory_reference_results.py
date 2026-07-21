from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVALUATION = (
    ROOT
    / "results/evidence_readiness_v3"
    / "single_expert_reference_audit.json"
)
SELECTION = (
    ROOT / "configs/evidence_readiness_reference_subset_v1.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "exploratory_reference_statistics.json"
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def wilson_interval(
    successes: int,
    trials: int,
    *,
    z: float = 1.959963984540054,
) -> tuple[float, float] | None:
    if trials <= 0:
        return None
    p = successes / trials
    z2 = z * z
    denominator = 1 + z2 / trials
    center = (p + z2 / (2 * trials)) / denominator
    half_width = (
        z
        * math.sqrt(
            p * (1 - p) / trials + z2 / (4 * trials * trials)
        )
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def exact_mcnemar_p_value(a_only: int, b_only: int) -> float | None:
    discordant = a_only + b_only
    if discordant == 0:
        return None
    tail = sum(
        math.comb(discordant, k)
        for k in range(0, min(a_only, b_only) + 1)
    ) / (2**discordant)
    return min(1.0, 2 * tail)


def main() -> int:
    evaluation = _json(EVALUATION)
    selection = _json(SELECTION)
    methods = {
        item["method"]: item for item in evaluation["methods"]
    }
    method_rows: list[dict[str, Any]] = []
    for method_name in ("agent", "direct_llm", "keyword_rule"):
        method = methods[method_name]
        accuracy_interval = wilson_interval(
            int(method["primary_value_correct_count"]),
            int(method["explicit_reference_count"]),
        )
        unsafe_interval = wilson_interval(
            int(method["unsafe_answer_count"]),
            int(method["answered_count"]),
        )
        method_rows.append(
            {
                "method": method_name,
                "correct": method["primary_value_correct_count"],
                "explicit_reference_count": method[
                    "explicit_reference_count"
                ],
                "accuracy": method[
                    "primary_value_accuracy_on_explicit_references"
                ],
                "accuracy_wilson_95_ci": list(accuracy_interval)
                if accuracy_interval
                else None,
                "unsafe_answers": method["unsafe_answer_count"],
                "answered_count": method["answered_count"],
                "unsafe_answer_fraction": method[
                    "unsafe_answer_fraction"
                ],
                "unsafe_answer_fraction_wilson_95_ci": (
                    list(unsafe_interval) if unsafe_interval else None
                ),
                "answer_coverage": method["answer_coverage"],
            }
        )

    correctness: dict[str, dict[str, bool]] = {}
    for row in evaluation["details"]:
        if row["reference_answerability"] != "explicit_answer":
            continue
        correctness.setdefault(row["paper_id"], {})[row["method"]] = bool(
            row["primary_value_match"]
        )
    pairwise_rows: list[dict[str, Any]] = []
    for method_a, method_b in [
        ("agent", "direct_llm"),
        ("agent", "keyword_rule"),
        ("direct_llm", "keyword_rule"),
    ]:
        a_only = 0
        b_only = 0
        both_correct = 0
        both_incorrect = 0
        for method_values in correctness.values():
            a_correct = method_values[method_a]
            b_correct = method_values[method_b]
            if a_correct and not b_correct:
                a_only += 1
            elif b_correct and not a_correct:
                b_only += 1
            elif a_correct and b_correct:
                both_correct += 1
            else:
                both_incorrect += 1
        pairwise_rows.append(
            {
                "method_a": method_a,
                "method_b": method_b,
                "a_only_correct": a_only,
                "b_only_correct": b_only,
                "both_correct": both_correct,
                "both_incorrect": both_incorrect,
                "discordant_count": a_only + b_only,
                "exact_mcnemar_two_sided_p": exact_mcnemar_p_value(
                    a_only, b_only
                ),
            }
        )

    selective = {
        item["method"]: {
            "definitive_readiness_reference_count": item["item_count"],
            "accepted_count": item["accepted_count"],
            "coverage": item["coverage"],
            "precision_among_acceptances": item[
                "precision_among_acceptances"
            ],
            "unsafe_acceptance_rate": item["unsafe_acceptance_rate"],
            "accepted_claim_recall": item["accepted_claim_recall"],
        }
        for item in evaluation["selective_readiness"]["methods"]
    }
    report = {
        "summary_id": "exploratory_reference_statistics_v1",
        "generated_at": "2026-07-20",
        "evaluation_design": selection["evaluation_design"],
        "selected_reference_count": selection[
            "selected_reference_count"
        ],
        "explicit_reference_count": next(iter(methods.values()))[
            "explicit_reference_count"
        ],
        "definitive_readiness_reference_count": next(
            iter(selective.values())
        )["definitive_readiness_reference_count"],
        "methods": method_rows,
        "paired_correctness": pairwise_rows,
        "selective_readiness": selective,
        "interpretation": {
            "agent_vs_direct_llm": (
                "The Agent was correct on one additional explicit-reference "
                "paper, but the paired discordance was too small to support "
                "a superiority claim."
            ),
            "agent_vs_keyword_rule": (
                "The Agent had substantially more correct values than the "
                "keyword rule on this fixed subset."
            ),
            "selective_readiness": (
                "The Agent readiness gate accepted no claims among the seven "
                "definitive readiness references. This avoided unsafe "
                "acceptance but yielded zero reusable-data coverage."
            ),
        },
        "claim_boundary": (
            "Confidence intervals and exact paired tests are descriptive "
            "secondary analyses of a post-checkpoint fixed 20-paper subset. "
            "They do not convert the experiment into a prospectively powered "
            "confirmatory comparison."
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
