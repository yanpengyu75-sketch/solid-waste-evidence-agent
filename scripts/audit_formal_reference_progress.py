from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

try:
    from scripts.evaluate_completed_formal_reference import (
        CONFIG,
        ROOT,
        _completed_row_errors,
        _json,
        _reference_selection,
        _workbook_rows,
    )
except ModuleNotFoundError:
    from evaluate_completed_formal_reference import (
        CONFIG,
        ROOT,
        _completed_row_errors,
        _json,
        _reference_selection,
        _workbook_rows,
    )


OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_reference_progress_audit.json"
)

REFERENCE_FIELDS = {
    "reference_answerability",
    "reference_outcome_kind",
    "reference_values_json",
    "reference_unit_or_type",
    "reference_basis",
    "reference_page",
    "reference_locator",
    "reference_table_or_figure",
    "reference_quote",
    "reference_conditions_complete",
    "reference_reconstruction_state",
    "reference_comparator_present",
    "reference_boundary_status",
    "reference_notes",
    "annotator_confidence",
}

FORBIDDEN_MACHINE_TOKENS = (
    "formal_agent_runs",
    "formal_baseline_runs",
    "formal_question_packets",
    '"agent_values":',
    '"direct_llm_values":',
    '"keyword_rule_values":',
    "provisional_anchor",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _xlsx_text(path: Path) -> str:
    chunks: list[str] = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith(".xml"):
                chunks.append(
                    archive.read(name).decode("utf-8", errors="ignore")
                )
    return "\n".join(chunks).casefold()


def _blank_reference_row(row: dict[str, Any]) -> bool:
    return all(
        not str(row.get(field, "")).strip()
        for field in REFERENCE_FIELDS
    )


def main() -> int:
    config = _json(CONFIG)
    selection = _reference_selection(config)
    selected_ids = list(selection["selected_paper_ids"])
    reserve_ids = list(selection["reserve_paper_ids"])
    selected_set = set(selected_ids)
    reserve_set = set(reserve_ids)
    workbook_path = ROOT / config["working_workbook"]
    packet = _json(ROOT / config["packet_json"])
    rows = _workbook_rows(workbook_path, config)
    packet_ids = {str(row["paper_id"]) for row in packet["rows"]}
    row_ids = {str(row.get("paper_id", "")) for row in rows}

    errors: list[str] = []
    warnings: list[str] = []
    if len(rows) != packet["row_count"]:
        errors.append("row_count_mismatch")
    if row_ids != packet_ids:
        errors.append("paper_id_set_mismatch")
    if selected_set | reserve_set != packet_ids:
        errors.append("reference_selection_does_not_partition_packet")
    if selected_set & reserve_set:
        errors.append("reference_selection_selected_reserve_overlap")
    if len(selected_ids) != int(selection["selected_reference_count"]):
        errors.append("reference_selection_selected_count_mismatch")
    if len(reserve_ids) != int(selection["reserve_reference_count"]):
        errors.append("reference_selection_reserve_count_mismatch")

    workbook = load_workbook(
        workbook_path,
        read_only=False,
        data_only=False,
    )
    sheet_name = config["reference_sheet"]
    if sheet_name not in workbook.sheetnames:
        errors.append("reference_sheet_missing")
        sheet_headers: list[str] = []
        validation_count = 0
    else:
        sheet = workbook[sheet_name]
        sheet_headers = [
            config["header_aliases"].get(
                str(value),
                str(value),
            )
            for value in next(sheet.iter_rows(values_only=True))
        ]
        validation_count = len(sheet.data_validations.dataValidation)
        if sheet_headers != packet["fields"]:
            errors.append("header_mapping_mismatch")
        if validation_count == 0:
            warnings.append("no_data_validation_rules_detected")

    workbook_text = _xlsx_text(workbook_path)
    for token in FORBIDDEN_MACHINE_TOKENS:
        if token.casefold() in workbook_text:
            errors.append(f"forbidden_machine_token:{token}")

    row_by_id = {str(row["paper_id"]): row for row in rows}
    selected_rows = [
        row_by_id[paper_id]
        for paper_id in selected_ids
        if paper_id in row_by_id
    ]
    reserve_rows = [
        row_by_id[paper_id]
        for paper_id in reserve_ids
        if paper_id in row_by_id
    ]
    completed_rows = [
        row
        for row in selected_rows
        if str(row.get("completed", "")).strip() == "yes"
    ]
    filled_rows = [
        row
        for row in selected_rows
        if str(row.get("reference_answerability", "")).strip()
    ]
    blank_rows = [
        row for row in selected_rows if _blank_reference_row(row)
    ]
    incomplete_nonblank_rows = [
        row
        for row in selected_rows
        if (
            str(row.get("completed", "")).strip() != "yes"
            and not _blank_reference_row(row)
        )
    ]
    reserve_completed_rows = [
        row
        for row in reserve_rows
        if str(row.get("completed", "")).strip() == "yes"
    ]
    reserve_nonblank_rows = [
        row for row in reserve_rows if not _blank_reference_row(row)
    ]
    if incomplete_nonblank_rows:
        errors.append("incomplete_rows_contain_reference_values")
    if reserve_completed_rows:
        errors.append("reserve_rows_marked_completed")
    if reserve_nonblank_rows:
        errors.append("reserve_rows_contain_reference_values")

    errors.extend(_completed_row_errors(completed_rows))

    for row in completed_rows:
        paper_id = str(row["paper_id"])
        answerability = str(
            row.get("reference_answerability", "")
        ).strip()
        raw_values = str(row.get("reference_values_json", "")).strip()
        quote = str(row.get("reference_quote", "")).strip()
        if answerability == "uncertain" and raw_values:
            warnings.append(
                f"{paper_id}:uncertain_row_contains_numeric_values"
            )
        if len(quote) < 20:
            warnings.append(f"{paper_id}:evidence_quote_is_short")
        if quote == "table1中的信息":
            warnings.append(f"{paper_id}:evidence_quote_is_placeholder")

    expected_count = int(selection["selected_reference_count"])
    formal_freeze_valid = (
        not errors
        and len(completed_rows) == expected_count
        and len(blank_rows) == 0
        and len(incomplete_nonblank_rows) == 0
        and len(reserve_completed_rows) == 0
        and len(reserve_nonblank_rows) == 0
    )
    partial_checkpoint_valid = (
        not errors
        and len(completed_rows) == len(filled_rows)
        and len(blank_rows) + len(completed_rows) == expected_count
    )
    report = {
        "audit_id": "formal_reference_progress_audit_v1",
        "generated_at": "2026-07-20",
        "working_workbook": str(workbook_path.relative_to(ROOT)),
        "working_workbook_sha256": _sha(workbook_path),
        "reference_selection_id": selection["selection_id"],
        "evaluation_design": selection["evaluation_design"],
        "reference_sheet": sheet_name,
        "sheet_headers_valid": sheet_headers == packet["fields"],
        "data_validation_rule_count": validation_count,
        "packet_reference_rows": len(rows),
        "expected_reference_rows": expected_count,
        "filled_reference_rows": len(filled_rows),
        "completed_reference_rows": len(completed_rows),
        "blank_reference_rows": len(blank_rows),
        "remaining_reference_rows": expected_count - len(completed_rows),
        "reserve_reference_rows": len(reserve_rows),
        "reserve_completed_rows": len(reserve_completed_rows),
        "reserve_nonblank_rows": len(reserve_nonblank_rows),
        "partial_checkpoint_valid": partial_checkpoint_valid,
        "formal_reference_freeze_valid": formal_freeze_valid,
        "exploratory_accuracy_claim_allowed": formal_freeze_valid,
        "formal_accuracy_superiority_claim_allowed": False,
        "formal_accuracy_claim_allowed": False,
        "machine_outputs_hidden": not any(
            token.casefold() in workbook_text
            for token in FORBIDDEN_MACHINE_TOKENS
        ),
        "errors": errors,
        "warnings": warnings,
        "status": (
            "frozen_exploratory_reference_complete"
            if formal_freeze_valid
            else "blocked_pending_remaining_reference"
        ),
        "claim_boundary": (
            "The selected 20-reference subset was frozen after the first "
            "10-row diagnostic checkpoint had been inspected. It supports "
            "descriptive accuracy, error-acceptance and selective-risk "
            "estimates for this fixed subset, but not confirmatory method "
            "superiority or universal solid-waste generalization."
        ),
    }
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if partial_checkpoint_valid else 2


if __name__ == "__main__":
    raise SystemExit(main())
