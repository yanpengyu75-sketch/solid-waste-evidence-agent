from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/evidence_readiness_single_expert_reference_v1.json"
)

REFERENCE_FIELDS = [
    "paper_id",
    "process_family_navigation_only",
    "doi",
    "title",
    "scientific_question",
    "pdf_path",
    "source_sha256",
    "annotation_status",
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
    "completed",
]

FORBIDDEN_COLUMNS = {
    "reference_outcome",
    "reference_values",
    "anchor_path",
    "question_packet_path",
    "agent_status",
    "agent_values",
    "direct_llm_values",
    "keyword_rule_values",
    "provisional_anchor",
}


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_reference_rows(
    manifest_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in manifest_rows:
        rows.append(
            {
                "paper_id": row["paper_id"],
                "process_family_navigation_only": row["process_family"],
                "doi": row["doi"],
                "title": row["title"],
                "scientific_question": row["scientific_question"],
                "pdf_path": str((ROOT / row["source_path"]).resolve()),
                "source_sha256": row["source_sha256"],
                "annotation_status": "not_started",
                "reference_answerability": "",
                "reference_outcome_kind": "",
                "reference_values_json": "",
                "reference_unit_or_type": "",
                "reference_basis": "",
                "reference_page": "",
                "reference_locator": "",
                "reference_table_or_figure": "",
                "reference_quote": "",
                "reference_conditions_complete": "",
                "reference_reconstruction_state": "",
                "reference_comparator_present": "",
                "reference_boundary_status": "",
                "reference_notes": "",
                "annotator_confidence": "",
                "completed": "no",
            }
        )
    return rows


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    input_freeze = _json(ROOT / config["agent_input_freeze_audit"])
    if _sha(manifest_path) != input_freeze[
        "agent_input_manifest_sha256"
    ]:
        raise RuntimeError("formal input manifest hash mismatch")
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        manifest_rows = list(csv.DictReader(stream))
    if set(manifest_rows[0]) & FORBIDDEN_COLUMNS:
        raise RuntimeError("formal manifest contains forbidden answer columns")
    rows = build_reference_rows(manifest_rows)

    csv_path = ROOT / config["template_csv"]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=REFERENCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    packet = {
        "reference_id": config["reference_id"],
        "designed_at": config["designed_at"],
        "annotator_design": config["annotator_design"],
        "row_count": len(rows),
        "agent_input_manifest": config["agent_input_manifest"],
        "agent_input_manifest_sha256": _sha(manifest_path),
        "machine_outputs_hidden": True,
        "provisional_anchors_hidden": True,
        "instructions": [
            "Use only the linked PDF and frozen scientific question.",
            "Do not inspect Agent, Direct LLM, keyword-rule or provisional-anchor outputs.",
            "Record one explicit reported answer when it is supported by the paper; otherwise choose uncertain or not_answerable.",
            "Enter scalar or range values as a JSON list, for example [82.5] or [12.1, 18.4].",
            "Copy one contiguous supporting sentence or table entry exactly and record its PDF page.",
            "Do not infer an unreported unit, denominator, dry or wet basis, condition, comparator or system boundary.",
            "Choose reconstructible only when the paper supplies enough inputs and a reported equation, table, source dataset or code to independently reproduce the result.",
            "Use uncertain whenever the PDF does not support a defensible decision.",
            "The process-family column is machine navigation metadata and must not determine the answer.",
            "Set completed=yes only after all applicable fields in the row have been checked."
        ],
        "definitions": {
            "reference_answerability": [
                "explicit_answer",
                "uncertain",
                "not_answerable"
            ],
            "reference_outcome_kind": [
                "scalar",
                "range",
                "replicates",
                "curve",
                "ranking",
                "optimum",
                "not_applicable",
                "uncertain"
            ],
            "reference_conditions_complete": [
                "yes",
                "no",
                "not_applicable",
                "uncertain"
            ],
            "reference_reconstruction_state": [
                "not_quantitatively_assessable",
                "reported_but_not_reconstructible",
                "reconstructible",
                "decision_stress_test_ready",
                "uncertain"
            ],
            "reference_comparator_present": [
                "yes",
                "no",
                "not_applicable",
                "uncertain"
            ],
            "reference_boundary_status": [
                "reported",
                "not_reported",
                "not_applicable",
                "uncertain"
            ],
            "annotator_confidence": [
                "high",
                "medium",
                "low"
            ]
        },
        "fields": REFERENCE_FIELDS,
        "rows": rows,
    }
    packet_path = ROOT / config["packet_json"]
    packet_path.write_text(
        json.dumps(packet, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(packet_path)
    print(csv_path)
    print(f"rows: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
