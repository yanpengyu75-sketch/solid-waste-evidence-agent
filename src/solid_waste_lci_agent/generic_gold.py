from __future__ import annotations

from typing import Any


GENERIC_GOLD_FIELDS = [
    "paper_id",
    "doi",
    "title",
    "process_family",
    "source_path",
    "annotation_row_id",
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
]


def build_blinded_generic_gold_rows(
    manifest_rows: list[dict[str, Any]],
    *,
    slots_per_paper: int = 40,
) -> list[dict[str, str]]:
    if slots_per_paper < 1:
        raise ValueError("slots_per_paper must be positive")
    output = []
    for paper in manifest_rows:
        for slot in range(1, slots_per_paper + 1):
            row = {field: "" for field in GENERIC_GOLD_FIELDS}
            row.update(
                {
                    "paper_id": str(paper["paper_id"]),
                    "doi": str(paper.get("doi", "")),
                    "title": str(paper.get("title", "")),
                    "process_family": str(paper["process_family"]),
                    "source_path": str(paper["source_path"]),
                    "annotation_row_id": (
                        f"{paper['paper_id']}::slot_{slot:02d}"
                    ),
                }
            )
            output.append(row)
    return output


def validate_blinded_generic_gold_rows(
    rows: list[dict[str, Any]],
) -> list[str]:
    issues = []
    allowed_scopes = {
        "",
        "paper",
        "flow",
        "operation",
        "performance",
    }
    allowed_status = {"", "reported", "not_reported", "needs_review"}
    seen = set()
    for row in rows:
        row_id = str(row.get("annotation_row_id", ""))
        if not row_id:
            issues.append("missing annotation_row_id")
        elif row_id in seen:
            issues.append(f"duplicate annotation_row_id: {row_id}")
        seen.add(row_id)
        if str(row.get("field_scope", "")) not in allowed_scopes:
            issues.append(f"invalid field_scope: {row_id}")
        if str(row.get("field_status", "")) not in allowed_status:
            issues.append(f"invalid field_status: {row_id}")
        if row.get("field_status") == "reported":
            for required in (
                "field_scope",
                "field_name",
                "value",
                "evidence_page",
                "evidence_quote",
                "annotator_id",
                "annotation_date",
            ):
                if not str(row.get(required, "")).strip():
                    issues.append(f"{row_id}: missing {required}")
    return issues
