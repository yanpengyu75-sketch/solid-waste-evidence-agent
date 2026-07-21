from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.formal_baselines import BaselineAnswer
from solid_waste_lci_agent.formal_reference_evaluation import (
    baseline_method_answer,
    evaluate_formal_methods,
    select_agent_claim,
)

try:
    from scripts.evaluate_completed_formal_reference import (
        CONFIG,
        ROOT,
        _claims,
        _json,
        _reference,
        _reference_selection,
        _workbook_rows,
    )
except ModuleNotFoundError:
    from evaluate_completed_formal_reference import (
        CONFIG,
        ROOT,
        _claims,
        _json,
        _reference,
        _reference_selection,
        _workbook_rows,
    )


REVIEW_CONFIG = ROOT / "configs/reference_quality_review_v1.json"
OFFICIAL_EVALUATION = (
    ROOT
    / "results/evidence_readiness_v3"
    / "single_expert_reference_audit.json"
)
FINAL_GATE = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_final_gate.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "reference_quality_sensitivity_v1.json"
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _method_answers(
    selected_ids: list[str],
    config: dict[str, Any],
) -> list[Any]:
    acceptance_mapping = config["baseline_acceptance_mapping"]
    agent_root = ROOT / "results/evidence_readiness_v3/formal_agent_runs"
    baseline_root = (
        ROOT / "results/evidence_readiness_v3/formal_baseline_runs"
    )
    manifest_path = ROOT / config["agent_input_manifest"]
    with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    manifest_by_id = {row["paper_id"]: row for row in manifest}
    answers: list[Any] = []
    for paper_id in selected_ids:
        row = manifest_by_id[paper_id]
        claims_path = agent_root / paper_id / "claim_extraction.json"
        readiness_path = agent_root / paper_id / "readiness_results.json"
        claims = _claims(claims_path) if claims_path.exists() else []
        readiness_rows = _json(readiness_path) if readiness_path.exists() else []
        readiness_by_claim = {
            item["claim_id"]: item for item in readiness_rows
        }
        answers.append(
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
            answers.append(
                baseline_method_answer(
                    paper_id,
                    answer,
                    acceptance_mapping,
                )
            )
    return answers


def _method_summary(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        row["method"]: {
            "item_count": row["item_count"],
            "explicit_reference_count": row["explicit_reference_count"],
            "primary_value_correct_count": row[
                "primary_value_correct_count"
            ],
            "primary_value_accuracy_on_explicit_references": row[
                "primary_value_accuracy_on_explicit_references"
            ],
            "unsafe_answer_count": row["unsafe_answer_count"],
            "unsafe_answer_fraction": row["unsafe_answer_fraction"],
        }
        for row in payload["methods"]
    }


def main() -> int:
    config = _json(CONFIG)
    review = _json(REVIEW_CONFIG)
    if (
        review.get("expert_confirmation", {}).get("status") == "confirmed"
        and OUTPUT.exists()
        and OFFICIAL_EVALUATION.exists()
        and FINAL_GATE.exists()
    ):
        historical = _json(OUTPUT)
        official = _json(OFFICIAL_EVALUATION)
        final_gate = _json(FINAL_GATE)
        historical.update(
            {
                "status": "superseded_by_confirmed_official_evaluation",
                "official_gold_modified": True,
                "review_config_sha256": _sha(REVIEW_CONFIG),
                "confirmation_resolution": {
                    "confirmed_at": review["expert_confirmation"][
                        "confirmed_at"
                    ],
                    "confirmed_correction_count": len(
                        review["proposed_corrections"]
                    ),
                    "official_reference_workbook_sha256": final_gate[
                        "reference_workbook_sha256"
                    ],
                    "official_evaluation_output": str(
                        OFFICIAL_EVALUATION.relative_to(ROOT)
                    ),
                    "official_final_gate": str(
                        FINAL_GATE.relative_to(ROOT)
                    ),
                    "official_metrics": _method_summary(official),
                },
                "claim_boundary": (
                    "This file preserves the pre-confirmation sensitivity "
                    "analysis. All six source-grounded corrections were "
                    "subsequently confirmed, applied to the official "
                    "Reference, refrozen and evaluated. Current reportable "
                    "descriptive results are governed by the official final "
                    "gate and paper claim gate."
                ),
            }
        )
        OUTPUT.write_text(
            json.dumps(historical, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(historical, ensure_ascii=False, indent=2))
        return 0

    selection = _reference_selection(config)
    selected_ids = list(selection["selected_paper_ids"])
    rows = _workbook_rows(ROOT / config["working_workbook"], config)
    row_by_id = {str(row["paper_id"]): copy.deepcopy(row) for row in rows}

    applied_overrides: list[dict[str, Any]] = []
    for correction in review["proposed_corrections"]:
        paper_id = correction["paper_id"]
        if paper_id not in selected_ids:
            raise ValueError(f"proposed_correction_not_in_selected_set:{paper_id}")
        proposed = correction["proposed_reference"]
        for field, value in proposed.items():
            row_by_id[paper_id][field] = "" if value is None else value
        applied_overrides.append(
            {
                "paper_id": paper_id,
                "current_reference": correction["current_reference"],
                "proposed_reference": proposed,
                "evidence_pdf": correction["evidence_pdf"],
                "evidence_render": correction["evidence_render"],
                "evidence_note": correction["evidence_note"],
            }
        )

    references = [_reference(row_by_id[paper_id]) for paper_id in selected_ids]
    method_answers = _method_answers(selected_ids, config)
    sensitivity = evaluate_formal_methods(
        references,
        method_answers,
        primary_relative_tolerance=float(
            config["primary_numeric_relative_tolerance"]
        ),
        sensitivity_relative_tolerance=float(
            config["numeric_sensitivity_relative_tolerance"]
        ),
        evaluation_id="reference_quality_sensitivity_v1",
    )
    official = _json(OFFICIAL_EVALUATION)
    before = _method_summary(official)
    after = _method_summary(sensitivity)
    deltas = {
        method: {
            key: after[method][key] - before[method][key]
            for key in (
                "explicit_reference_count",
                "primary_value_correct_count",
                "primary_value_accuracy_on_explicit_references",
                "unsafe_answer_count",
                "unsafe_answer_fraction",
            )
        }
        for method in after
    }
    output = {
        "analysis_id": "reference_quality_sensitivity_v1",
        "generated_at": "2026-07-20",
        "status": "sensitivity_complete_pending_expert_confirmation",
        "official_gold_modified": False,
        "review_config": str(REVIEW_CONFIG.relative_to(ROOT)),
        "review_config_sha256": _sha(REVIEW_CONFIG),
        "official_reference_workbook": config["working_workbook"],
        "official_reference_workbook_sha256": _sha(
            ROOT / config["working_workbook"]
        ),
        "proposed_corrections": applied_overrides,
        "official_metrics_before": before,
        "sensitivity_metrics_if_all_proposed_confirmed": after,
        "metric_deltas_if_all_proposed_confirmed": deltas,
        "claim_boundary": (
            "This is a sensitivity analysis only. The proposed corrections "
            "have not been written into the blinded expert Reference and "
            "must not be reported as final results until the expert confirms "
            "all proposed source-grounded changes and the official gate is "
            "rerun."
        ),
    }
    OUTPUT.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
