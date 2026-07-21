from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from solid_waste_lci_agent.evidence_readiness import ClaimReadinessInput
from solid_waste_lci_agent.formal_baselines import BaselineAnswer
from solid_waste_lci_agent.formal_reference_evaluation import (
    ExpertReference,
    baseline_method_answer,
    evaluate_formal_methods,
    select_agent_claim,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/evidence_readiness_single_expert_reference_v1.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "single_expert_reference_audit.json"
)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _reference_selection(config: dict[str, Any]) -> dict[str, Any]:
    selection_path = ROOT / config["reference_selection_manifest"]
    selection = _json(selection_path)
    selected = list(selection.get("selected_paper_ids", []))
    reserve = list(selection.get("reserve_paper_ids", []))
    if len(selected) != int(selection["selected_reference_count"]):
        raise ValueError("reference_selection_selected_count_mismatch")
    if len(reserve) != int(selection["reserve_reference_count"]):
        raise ValueError("reference_selection_reserve_count_mismatch")
    if len(set(selected)) != len(selected):
        raise ValueError("reference_selection_selected_ids_not_unique")
    if len(set(reserve)) != len(reserve):
        raise ValueError("reference_selection_reserve_ids_not_unique")
    if set(selected) & set(reserve):
        raise ValueError("reference_selection_selected_reserve_overlap")
    return selection


def _normalize_reference_row(
    row: dict[str, Any],
    value_aliases: dict[str, dict[str, str]],
) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for field, value in row.items():
        aliases = value_aliases.get(field, {})
        text = "" if value is None else str(value).strip()
        normalized[field] = aliases.get(text, value)
    return normalized


def _workbook_rows(
    path: Path,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    workbook = load_workbook(path, read_only=True, data_only=False)
    sheet_name = str(config.get("reference_sheet", "Reference"))
    sheet = workbook[sheet_name]
    rows = list(sheet.iter_rows(values_only=True))
    header_aliases = config.get("header_aliases", {})
    headers = [
        header_aliases.get(str(value), str(value))
        for value in rows[0]
    ]
    return [
        _normalize_reference_row(
            {
                header: ("" if value is None else value)
                for header, value in zip(headers, row, strict=True)
            },
            config.get("value_aliases", {}),
        )
        for row in rows[1:]
        if any(value is not None for value in row)
    ]


def _reference(row: dict[str, Any]) -> ExpertReference:
    raw_values = str(row["reference_values_json"]).strip()
    values = json.loads(raw_values) if raw_values else []
    page_value = str(row["reference_page"]).strip()
    return ExpertReference(
        paper_id=str(row["paper_id"]),
        scientific_question=str(row["scientific_question"]),
        answerability=str(row["reference_answerability"]),
        outcome_kind=str(row["reference_outcome_kind"]),
        values=values,
        unit_or_type=(
            str(row["reference_unit_or_type"]).strip() or None
        ),
        basis=str(row["reference_basis"]).strip() or None,
        page=int(float(page_value)) if page_value else None,
        quote=str(row["reference_quote"]),
        reconstruction_state=str(
            row["reference_reconstruction_state"]
        ),
        annotator_confidence=str(row["annotator_confidence"]),
    )


def _completed_row_errors(rows: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    answerability_values = {
        "explicit_answer",
        "uncertain",
        "not_answerable",
    }
    reconstruction_values = {
        "not_quantitatively_assessable",
        "reported_but_not_reconstructible",
        "reconstructible",
        "decision_stress_test_ready",
        "uncertain",
    }
    for row in rows:
        paper_id = str(row.get("paper_id", ""))
        answerability = str(
            row.get("reference_answerability", "")
        ).strip()
        reconstruction = str(
            row.get("reference_reconstruction_state", "")
        ).strip()
        confidence = str(
            row.get("annotator_confidence", "")
        ).strip()
        annotation_status = str(
            row.get("annotation_status", "")
        ).strip()
        if annotation_status != "completed":
            errors.append(f"{paper_id}:annotation_status_not_completed")
        if answerability not in answerability_values:
            errors.append(f"{paper_id}:invalid_answerability")
        if reconstruction not in reconstruction_values:
            errors.append(f"{paper_id}:invalid_reconstruction_state")
        if confidence not in {"high", "medium", "low"}:
            errors.append(f"{paper_id}:invalid_annotator_confidence")
        if answerability == "explicit_answer":
            if not str(row.get("reference_outcome_kind", "")).strip():
                errors.append(f"{paper_id}:outcome_kind_missing")
            raw_values = str(
                row.get("reference_values_json", "")
            ).strip()
            try:
                values = json.loads(raw_values)
            except json.JSONDecodeError:
                values = None
            if not isinstance(values, list) or not values:
                errors.append(f"{paper_id}:reference_values_invalid")
            if not str(row.get("reference_quote", "")).strip():
                errors.append(f"{paper_id}:reference_quote_missing")
            if not str(row.get("reference_page", "")).strip():
                errors.append(f"{paper_id}:reference_page_missing")
    return errors


def _claims(path: Path) -> list[ClaimReadinessInput]:
    payload = _json(path)
    return [
        ClaimReadinessInput.model_validate(item)
        for item in payload["claims"]
    ]


def main() -> int:
    config = _json(CONFIG)
    selection = _reference_selection(config)
    selected_ids = list(selection["selected_paper_ids"])
    reserve_ids = list(selection["reserve_paper_ids"])
    working = ROOT / config["working_workbook"]
    rows = _workbook_rows(working, config)
    packet = _json(ROOT / config["packet_json"])
    canonical_by_id = {
        str(row["paper_id"]): row for row in packet["rows"]
    }
    if {str(row.get("paper_id", "")) for row in rows} != set(
        canonical_by_id
    ):
        print(
            json.dumps(
                {
                    "status": "blocked_reference_item_set_mismatch",
                    "expected_rows": len(canonical_by_id),
                    "present_rows": len(rows),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    row_by_id = {str(row["paper_id"]): row for row in rows}
    packet_ids = set(canonical_by_id)
    selected_set = set(selected_ids)
    reserve_set = set(reserve_ids)
    if (
        selected_set | reserve_set != packet_ids
        or selected_set & reserve_set
        or len(selected_ids) != int(selection["selected_reference_count"])
        or len(reserve_ids) != int(selection["reserve_reference_count"])
    ):
        print(
            json.dumps(
                {
                    "status": "blocked_reference_selection_manifest_mismatch",
                    "packet_count": len(packet_ids),
                    "selected_count": len(selected_ids),
                    "reserve_count": len(reserve_ids),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    if not selected_set <= set(row_by_id):
        print(
            json.dumps(
                {
                    "status": "blocked_reference_selection_item_missing",
                    "missing_selected_ids": sorted(
                        selected_set - set(row_by_id)
                    ),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    selected_rows = [row_by_id[paper_id] for paper_id in selected_ids]
    reserve_rows = [row_by_id[paper_id] for paper_id in reserve_ids]
    for row in rows:
        canonical = canonical_by_id[str(row["paper_id"])]
        row["scientific_question"] = canonical["scientific_question"]
    completed = [
        row
        for row in selected_rows
        if str(row.get("completed", "")).strip().casefold() == "yes"
    ]
    reserve_completed = [
        row
        for row in reserve_rows
        if str(row.get("completed", "")).strip().casefold() == "yes"
    ]
    if (
        len(selected_rows) != int(selection["selected_reference_count"])
        or len(completed) != int(selection["selected_reference_count"])
        or reserve_completed
    ):
        print(
            json.dumps(
                {
                    "status": "blocked_incomplete_or_reserve_reference",
                    "expected_selected_rows": int(
                        selection["selected_reference_count"]
                    ),
                    "present_selected_rows": len(selected_rows),
                    "completed_rows": len(completed),
                    "reserve_completed_rows": len(reserve_completed),
                    "working_workbook": str(working),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    row_errors = _completed_row_errors(completed)
    if row_errors:
        print(
            json.dumps(
                {
                    "status": "blocked_invalid_completed_reference",
                    "error_count": len(row_errors),
                    "errors": row_errors,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    references = [_reference(row) for row in completed]
    acceptance_mapping = config["baseline_acceptance_mapping"]
    method_answers = []
    agent_root = (
        ROOT / "results/evidence_readiness_v3/formal_agent_runs"
    )
    baseline_root = (
        ROOT / "results/evidence_readiness_v3/formal_baseline_runs"
    )
    manifest_path = ROOT / config["agent_input_manifest"]
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        manifest = list(csv.DictReader(stream))
    manifest_by_id = {row["paper_id"]: row for row in manifest}
    missing_manifest_ids = sorted(selected_set - set(manifest_by_id))
    if missing_manifest_ids:
        print(
            json.dumps(
                {
                    "status": "blocked_selected_manifest_item_missing",
                    "missing_selected_ids": missing_manifest_ids,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    for paper_id in selected_ids:
        row = manifest_by_id[paper_id]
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
                    acceptance_mapping,
                )
            )
    result = evaluate_formal_methods(
        references,
        method_answers,
        primary_relative_tolerance=float(
            config["primary_numeric_relative_tolerance"]
        ),
        sensitivity_relative_tolerance=float(
            config["numeric_sensitivity_relative_tolerance"]
        ),
        evaluation_id="evidence_readiness_formal_reference_v1",
    )
    result.update(
        {
            "generated_at": "2026-07-20",
            "annotator_design": config["annotator_design"],
            "working_workbook_sha256": _sha(working),
            "completed_reference_count": len(completed),
            "reference_population_count": len(rows),
            "selected_reference_count": len(completed),
            "reserve_reference_count": len(reserve_rows),
            "reference_selection_id": selection["selection_id"],
            "evaluation_design": selection["evaluation_design"],
            "exploratory_accuracy_claim_allowed": result["status"]
            == "complete",
            "confirmatory_superiority_claim_allowed": False,
            "formal_accuracy_claim_allowed": False,
        }
    )
    OUTPUT.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
