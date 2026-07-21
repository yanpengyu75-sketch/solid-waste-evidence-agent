from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

try:
    from scripts.evaluate_completed_formal_reference import (
        CONFIG,
        ROOT,
        _claims,
        _json,
        _reference,
        _workbook_rows,
    )
except ModuleNotFoundError:
    from evaluate_completed_formal_reference import (
        CONFIG,
        ROOT,
        _claims,
        _json,
        _reference,
        _workbook_rows,
    )
from solid_waste_lci_agent.formal_baselines import BaselineAnswer
from solid_waste_lci_agent.formal_reference_evaluation import (
    baseline_method_answer,
    evaluate_formal_methods,
    select_agent_claim,
)


OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "partial_reference_diagnostic.json"
)


def main() -> int:
    config = _json(CONFIG)
    packet = _json(ROOT / config["packet_json"])
    canonical_questions = {
        str(row["paper_id"]): row["scientific_question"]
        for row in packet["rows"]
    }
    rows = _workbook_rows(
        ROOT / config["working_workbook"],
        config,
    )
    completed_rows = [
        row
        for row in rows
        if str(row.get("completed", "")).strip() == "yes"
    ]
    references = []
    completed_ids: set[str] = set()
    for row in completed_rows:
        paper_id = str(row["paper_id"])
        row = dict(row)
        row["scientific_question"] = canonical_questions[paper_id]
        references.append(_reference(row))
        completed_ids.add(paper_id)

    agent_root = (
        ROOT / "results/evidence_readiness_v3/formal_agent_runs"
    )
    baseline_root = (
        ROOT / "results/evidence_readiness_v3/formal_baseline_runs"
    )
    manifest_path = ROOT / config["agent_input_manifest"]
    method_answers = []
    with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    for row in manifest:
        paper_id = row["paper_id"]
        if paper_id not in completed_ids:
            continue
        claims_path = agent_root / paper_id / "claim_extraction.json"
        readiness_path = agent_root / paper_id / "readiness_results.json"
        claims = _claims(claims_path) if claims_path.exists() else []
        readiness_rows = (
            _json(readiness_path) if readiness_path.exists() else []
        )
        readiness_by_claim = {
            item["claim_id"]: item for item in readiness_rows
        }
        method_answers.append(
            select_agent_claim(
                paper_id,
                row["scientific_question"],
                claims,
                readiness_by_claim,
            )
        )
        for method in ("direct_llm", "keyword_rule"):
            answer = BaselineAnswer.model_validate(
                _json(baseline_root / paper_id / f"{method}.json")
            )
            method_answers.append(
                baseline_method_answer(
                    paper_id,
                    answer,
                    config["baseline_acceptance_mapping"],
                )
            )

    if not references:
        raise RuntimeError("no completed reference rows found")
    result = evaluate_formal_methods(
        references,
        method_answers,
        primary_relative_tolerance=float(
            config["primary_numeric_relative_tolerance"]
        ),
        sensitivity_relative_tolerance=float(
            config["numeric_sensitivity_relative_tolerance"]
        ),
        evaluation_id="partial_reference_diagnostic_v1",
    )
    explicit_count = sum(
        reference.answerability == "explicit_answer"
        for reference in references
    )
    for method in result["methods"]:
        correct = method["primary_value_correct_count"]
        method["equivalent_correct_per_100"] = (
            100 * correct / explicit_count if explicit_count else None
        )
        method["equivalent_unsafe_answers_per_100_answered"] = (
            100 * method["unsafe_answer_fraction"]
            if method["unsafe_answer_fraction"] is not None
            else None
        )
        method["is_formal_result"] = False

    selective_item_counts = result["selective_readiness"].get(
        "item_count_by_method",
        {},
    )
    selective_reference_count = (
        min(selective_item_counts.values())
        if selective_item_counts
        else 0
    )
    result.update(
        {
            "status": "diagnostic_not_formal",
            "reference_count": len(references),
            "expected_reference_count": len(packet["rows"]),
            "completed_reference_count": len(references),
            "remaining_reference_count": len(packet["rows"]) - len(references),
            "explicit_reference_count": explicit_count,
            "formal_accuracy_claim_allowed": False,
            "formal_error_acceptance_claim_allowed": False,
            "formal_risk_coverage_claim_allowed": False,
            "risk_coverage_interpretation": (
                "not_estimable_only_one_non_uncertain_readiness_reference"
                if selective_reference_count <= 1
                else "diagnostic_only"
            ),
            "claim_boundary": (
                "This is a partial diagnostic using only completed reference "
                "rows. The equivalent-per-100 values are normalized rates, "
                "not results from a 100-paper sample. Formal accuracy, "
                "error-acceptance and risk-coverage claims remain blocked "
                "until all frozen reference rows are completed."
            ),
        }
    )
    OUTPUT.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
