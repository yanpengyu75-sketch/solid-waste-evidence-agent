from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from openpyxl import load_workbook

from solid_waste_lci_agent.generic_gold import (
    validate_blinded_generic_gold_rows,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKBOOK = (
    ROOT
    / "outputs/final_human_packet_v1"
    / "最终人工填写包_v1.xlsx"
)
SCREENING_CSV = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "screening_human_reference_template.csv"
)
GENERIC_CSV = (
    ROOT
    / "data/corpus/gold/generic_extraction_v1"
    / "blinded_reference_template.csv"
)
PREVIEW_ROOT = ROOT / "results/human_workbook_import_preview_v1"


def _canonical_header(value: object) -> str:
    text = str(value or "").strip()
    match = re.search(r"\(([^()]+)\)\s*$", text)
    if match:
        return match.group(1).strip()
    return {"DOI": "doi"}.get(text, text)


def _csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _sheet_rows(workbook, sheet_name: str) -> list[dict[str, str]]:
    sheet = workbook[sheet_name]
    headers = [
        _canonical_header(cell.value) for cell in sheet[4]
    ]
    rows = []
    for values in sheet.iter_rows(
        min_row=5,
        max_col=len(headers),
        values_only=True,
    ):
        rows.append(
            {
                header: (
                    value.isoformat()
                    if hasattr(value, "isoformat")
                    else str(value)
                    if value is not None
                    else ""
                )
                for header, value in zip(headers, values, strict=True)
            }
        )
    return rows


def _overlay(
    template: list[dict[str, str]],
    workbook_rows: list[dict[str, str]],
    *,
    immutable: tuple[str, ...],
    editable: tuple[str, ...],
) -> list[dict[str, str]]:
    if len(template) != len(workbook_rows):
        raise ValueError(
            f"row count changed: template={len(template)}, "
            f"workbook={len(workbook_rows)}"
        )
    output = []
    for index, (source, entered) in enumerate(
        zip(template, workbook_rows, strict=True),
        start=1,
    ):
        for field in immutable:
            if str(source.get(field, "")).strip() != str(
                entered.get(field, "")
            ).strip():
                raise ValueError(
                    f"immutable field changed at row {index}: {field}"
                )
        row = dict(source)
        for field in editable:
            row[field] = str(entered.get(field, "")).strip()
        output.append(row)
    return output


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Import the simplified human workbook into the canonical CSV "
            "templates. It never reads Agent predictions."
        )
    )
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Overwrite the canonical CSV templates after validation.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    workbook = load_workbook(args.workbook, data_only=False)
    screening_template = _csv_rows(SCREENING_CSV)
    generic_template = _csv_rows(GENERIC_CSV)
    screening = _overlay(
        screening_template,
        _sheet_rows(workbook, "筛选20篇"),
        immutable=("paper_id", "doi", "title", "waste_class", "source_path"),
        editable=(
            "reference_decision",
            "primary_exclusion_reason",
            "mixture_evidence_locator",
            "strength_28d_evidence_locator",
            "decision_evidence_quote",
            "annotator_id",
            "annotation_date",
            "notes",
        ),
    )
    generic = _overlay(
        generic_template,
        _sheet_rows(workbook, "通用Gold 6篇"),
        immutable=("paper_id", "title", "source_path"),
        editable=(
            "field_scope",
            "object_name",
            "object_role_or_type",
            "field_name",
            "value",
            "unit",
            "basis",
            "field_status",
            "evidence_page",
            "evidence_locator",
            "evidence_quote",
            "annotator_id",
            "annotation_date",
            "notes",
        ),
    )
    screening_decisions = {
        row["reference_decision"] for row in screening
    } - {"", "include", "exclude", "uncertain"}
    if screening_decisions:
        raise ValueError(
            f"invalid screening decisions: {sorted(screening_decisions)}"
        )
    generic_issues = validate_blinded_generic_gold_rows(generic)
    if generic_issues:
        raise ValueError("; ".join(generic_issues[:20]))
    if args.apply:
        screening_output = SCREENING_CSV
        generic_output = GENERIC_CSV
    else:
        screening_output = PREVIEW_ROOT / "screening_reference_preview.csv"
        generic_output = PREVIEW_ROOT / "generic_gold_preview.csv"
    _write_csv(screening_output, screening)
    _write_csv(generic_output, generic)
    print(
        f"screening rows: {len(screening)} -> {screening_output}\n"
        f"generic rows: {len(generic)} -> {generic_output}\n"
        f"applied: {args.apply}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
