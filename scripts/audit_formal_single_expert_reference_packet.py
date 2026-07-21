from __future__ import annotations

import csv
import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/evidence_readiness_single_expert_reference_v1.json"
)
FORBIDDEN_TEXT = (
    "formal_agent_runs",
    "formal_baseline_runs",
    "formal_question_packets",
    "question_packet_path",
    "anchor_path",
    "\"agent_values\":",
    "\"direct_llm_values\":",
    "\"keyword_rule_values\":",
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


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


def _workbook_rows(
    path: Path,
    *,
    sheet_name: str,
    header_aliases: dict[str, str],
    value_aliases: dict[str, dict[str, str]],
) -> tuple[list[str], list[dict[str, Any]]]:
    workbook = load_workbook(path, read_only=True, data_only=False)
    sheet = workbook[sheet_name]
    values = list(sheet.iter_rows(values_only=True))
    headers = [
        header_aliases.get(str(value), str(value))
        for value in values[0]
    ]
    rows: list[dict[str, Any]] = []
    for value_row in values[1:]:
        if not any(value is not None for value in value_row):
            continue
        row: dict[str, Any] = {}
        for field, value in zip(headers, value_row, strict=True):
            text = "" if value is None else str(value).strip()
            row[field] = value_aliases.get(field, {}).get(
                text,
                "" if value is None else value,
            )
        rows.append(row)
    return headers, rows


def main() -> int:
    config = _json(CONFIG)
    packet_path = ROOT / config["packet_json"]
    csv_path = ROOT / config["template_csv"]
    template_workbook = ROOT / config["template_workbook"]
    working_workbook = ROOT / config["working_workbook"]
    packet = _json(packet_path)
    with csv_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))

    errors: list[str] = []
    for path in (template_workbook, working_workbook):
        if not path.exists():
            errors.append(f"workbook_missing:{path.relative_to(ROOT)}")
    text_sources = [
        packet_path.read_text(encoding="utf-8").casefold(),
        csv_path.read_text(encoding="utf-8").casefold(),
    ]
    if template_workbook.exists():
        text_sources.append(_xlsx_text(template_workbook))
    if working_workbook.exists():
        text_sources.append(_xlsx_text(working_workbook))
    for token in FORBIDDEN_TEXT:
        if any(token in text for text in text_sources):
            errors.append(f"forbidden_machine_output_token:{token}")

    metadata_fields = {
        "paper_id",
        "process_family_navigation_only",
        "doi",
        "title",
        "scientific_question",
        "pdf_path",
        "source_sha256",
        "annotation_status",
        "completed",
    }
    blank_reference_rows = 0
    for row in rows:
        reference_values = [
            value
            for key, value in row.items()
            if key not in metadata_fields
        ]
        if all(not str(value).strip() for value in reference_values):
            blank_reference_rows += 1
    if packet.get("row_count") != 33 or len(rows) != 33:
        errors.append("reference_row_count_not_33")
    if blank_reference_rows != 33:
        errors.append("reference_template_not_blank")

    localized_headers: list[str] = []
    localized_rows: list[dict[str, Any]] = []
    if working_workbook.exists():
        try:
            localized_headers, localized_rows = _workbook_rows(
                working_workbook,
                sheet_name=config["reference_sheet"],
                header_aliases=config["header_aliases"],
                value_aliases=config["value_aliases"],
            )
        except (KeyError, ValueError) as exc:
            errors.append(f"localized_workbook_unreadable:{exc}")
    if localized_headers and localized_headers != packet["fields"]:
        errors.append("localized_header_mapping_mismatch")
    localized_paper_ids = {
        str(row.get("paper_id", "")) for row in localized_rows
    }
    packet_paper_ids = {
        str(row["paper_id"]) for row in packet["rows"]
    }
    if localized_rows and localized_paper_ids != packet_paper_ids:
        errors.append("localized_paper_id_set_mismatch")
    localized_blank_reference_rows = 0
    localized_completed_rows = 0
    for row in localized_rows:
        reference_values = [
            value
            for key, value in row.items()
            if key not in metadata_fields
        ]
        if all(not str(value).strip() for value in reference_values):
            localized_blank_reference_rows += 1
        if str(row.get("completed", "")).strip() == "yes":
            localized_completed_rows += 1
    if len(localized_rows) != 33:
        errors.append("localized_reference_row_count_not_33")
    if localized_blank_reference_rows != 33:
        errors.append("localized_reference_not_blank")
    if localized_completed_rows != 0:
        errors.append("localized_reference_has_completed_rows")

    template_expected_sha256 = config.get(
        "template_workbook_expected_sha256"
    )
    if (
        template_workbook.exists()
        and template_expected_sha256
        and _sha(template_workbook) != template_expected_sha256
    ):
        errors.append("english_template_workbook_hash_changed")

    report = {
        "audit_id": "formal_single_expert_reference_packet_v1",
        "generated_at": "2026-07-16",
        "annotator_design": "single_expert_blinded_reference",
        "row_count": len(rows),
        "blank_reference_row_count": blank_reference_rows,
        "machine_outputs_hidden": not any(
            error.startswith("forbidden_machine_output_token")
            for error in errors
        ),
        "provisional_anchors_hidden": (
            "anchor_path" not in "\n".join(text_sources)
            and "formal_question_packets" not in "\n".join(text_sources)
        ),
        "packet_json_sha256": _sha(packet_path),
        "template_csv_sha256": _sha(csv_path),
        "template_workbook_sha256": (
            _sha(template_workbook)
            if template_workbook.exists()
            else None
        ),
        "working_workbook_initial_sha256": (
            _sha(working_workbook)
            if working_workbook.exists()
            else None
        ),
        "english_template_hash_unchanged": (
            template_workbook.exists()
            and _sha(template_workbook)
            == template_expected_sha256
        ),
        "localized_reference_sheet": config["reference_sheet"],
        "localized_header_mapping_valid": (
            localized_headers == packet["fields"]
        ),
        "localized_row_count": len(localized_rows),
        "localized_blank_reference_row_count": (
            localized_blank_reference_rows
        ),
        "completed_reference_count": localized_completed_rows,
        "localization_scope": "UI/input localization only",
        "metric_logic_changed": False,
        "formal_accuracy_claim_allowed": False,
        "error_count": len(errors),
        "errors": errors,
        "claim_boundary": (
            "This audit verifies a blank, blinded single-expert reference "
            "packet and its Chinese UI/input localization. It does not "
            "create or infer reference answers, and it does not alter the "
            "frozen evaluation metrics."
        ),
    }
    output = ROOT / config["packet_audit"]
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
