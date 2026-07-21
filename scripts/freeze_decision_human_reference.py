from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_human_reference import (
    human_reference_payload,
    load_human_reference_rows,
    validate_human_reference_row,
)
from solid_waste_lci_agent.ingest import ingest_document, locate_quote


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_method_run_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> int:
    config = _json(CONFIG)
    workbook_path = ROOT / config["human_reference_workbook"]
    manifest_path = ROOT / config["agent_input_manifest"]
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        manifest_rows = list(csv.DictReader(stream))
    manifest = {row["paper_id"]: row for row in manifest_rows}
    rows = load_human_reference_rows(workbook_path)
    issues = []
    if len(rows) != len(manifest_rows):
        issues.append(
            f"reference_row_count:{len(rows)}"
            f"!=manifest_row_count:{len(manifest_rows)}"
        )
    if {row["paper_id"] for row in rows} != set(manifest):
        issues.append("reference_paper_id_set_mismatch")

    quote_checks = []
    for row in rows:
        expected = manifest.get(row["paper_id"])
        if expected is None:
            continue
        for field in ("doi", "scientific_question", "decision_type"):
            if str(row[field]) != str(expected[field]):
                issues.append(
                    f"row_{row['row_number']}:{row['paper_id']}:"
                    f"{field}_mismatch"
                )
        issues.extend(validate_human_reference_row(row))
        if (
            row["annotation_status"] == "已完成"
            and row["item_validity"] == "有效"
            and row["evidence_quote"]
        ):
            source = ROOT / expected["source_path"]
            if _sha(source) != expected["source_sha256"]:
                issues.append(
                    f"{row['paper_id']}:source_hash_mismatch"
                )
                continue
            verified, note, matched_page = locate_quote(
                ingest_document(source),
                page=row["evidence_page"],
                quote=row["evidence_quote"],
            )
            quote_checks.append(
                {
                    "paper_id": row["paper_id"],
                    "verified": verified,
                    "matched_page": matched_page,
                    "verification_note": note,
                }
            )
            if not verified:
                issues.append(
                    f"{row['paper_id']}:human_evidence_quote_not_verified"
                )

    complete = not issues
    frozen = {
        "reference_id": "decision_human_reference_v1",
        "reference_class": "single_expert_blinded_reference",
        "workbook_sha256": _sha(workbook_path),
        "manifest_sha256": _sha(manifest_path),
        "item_count": len(rows),
        "items": [
            human_reference_payload(row)
            for row in rows
            if row["annotation_status"] == "已完成"
        ],
        "blinding_contract": (
            "The annotator used only the workbook, source PDFs and "
            "supplements, without inspecting method outputs or the "
            "machine-provisional question Reference."
        ),
        "complete": complete,
    }
    audit = {
        "audit_id": "decision_human_reference_freeze_audit_v1",
        "workbook": config["human_reference_workbook"],
        "workbook_sha256": _sha(workbook_path),
        "expected_item_count": len(manifest_rows),
        "observed_item_count": len(rows),
        "completed_item_count": sum(
            row["annotation_status"] == "已完成" for row in rows
        ),
        "valid_item_count": sum(
            row["item_validity"] == "有效" for row in rows
        ),
        "invalid_item_count": sum(
            row["item_validity"] == "无效" for row in rows
        ),
        "uncertain_item_count": sum(
            row["item_validity"] == "不确定" for row in rows
        ),
        "verified_human_quote_count": sum(
            item["verified"] for item in quote_checks
        ),
        "quote_checks": quote_checks,
        "issue_count": len(issues),
        "issues": issues,
        "freeze_valid": complete,
    }
    _write(ROOT / config["human_reference_freeze_audit"], audit)
    if complete:
        _write(ROOT / config["human_reference_frozen"], frozen)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
