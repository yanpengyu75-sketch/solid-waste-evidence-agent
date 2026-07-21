from __future__ import annotations

import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path
from typing import Any

try:
    from scripts.freeze_claim_external_challenge import FROZEN_CORE_FILES
except ModuleNotFoundError:
    from freeze_claim_external_challenge import FROZEN_CORE_FILES


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evidence_readiness_formal_agent_run_v1.json"
FIELDS = [
    "paper_id",
    "doi",
    "title",
    "process_family",
    "source_path",
    "source_sha256",
    "scientific_question",
    "max_claims",
    "used_for_tuning",
    "eligible_for_formal_evaluation",
    "machine_provisional_reference_not_gold",
]


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_blob(commit: str, path: str) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", f"{commit}:{path}"],
        cwd=ROOT,
        text=True,
    ).strip()


def _current_blob(path: str) -> str:
    return subprocess.check_output(
        ["git", "hash-object", path],
        cwd=ROOT,
        text=True,
    ).strip()


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _write_frozen(path: Path, content: bytes) -> None:
    if path.exists() and path.read_bytes() != content:
        raise RuntimeError(
            f"refusing to mutate frozen artifact: {path.relative_to(ROOT)}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def main() -> int:
    config = _json(CONFIG)
    source_manifest = ROOT / config["source_manifest"]
    uniqueness_path = ROOT / config["question_uniqueness_audit"]
    construction_freeze_path = (
        ROOT / config["question_construction_freeze_audit"]
    )
    packet_root = ROOT / config["question_packet_root"]
    output_manifest = ROOT / config["agent_input_manifest"]
    output_audit = ROOT / config["agent_input_freeze_audit"]
    output_root = ROOT / config["agent_output_root"]
    execution_audit = ROOT / config["formal_execution_audit"]
    with source_manifest.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        source_rows = list(csv.DictReader(stream))
    source_by_id = {row["paper_id"]: row for row in source_rows}
    uniqueness = _json(uniqueness_path)
    construction_freeze = _json(construction_freeze_path)
    eligible_rows = [
        row
        for row in uniqueness["papers"]
        if row.get("eligible_for_agent_input_freeze") is True
    ]
    manifest_rows: list[dict[str, Any]] = []
    packet_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in eligible_rows:
        paper_id = item["paper_id"]
        source = source_by_id.get(paper_id)
        if source is None:
            errors.append(f"eligible_packet_missing_source:{paper_id}")
            continue
        packet_path = packet_root / paper_id / "question_packet.json"
        packet = _json(packet_path)
        if (
            packet["scientific_question"]
            != item["scientific_question"]
        ):
            errors.append(f"question_mismatch:{paper_id}")
            continue
        manifest_rows.append(
            {
                "paper_id": paper_id,
                "doi": source["doi"],
                "title": source["title"],
                "process_family": source["process_family"],
                "source_path": source["local_path"],
                "source_sha256": source["sha256"],
                "scientific_question": packet[
                    "scientific_question"
                ],
                "max_claims": int(config["max_claims"]),
                "used_for_tuning": False,
                "eligible_for_formal_evaluation": True,
                "machine_provisional_reference_not_gold": True,
            }
        )
        packet_rows.append(
            {
                "paper_id": paper_id,
                "packet_path": str(packet_path.relative_to(ROOT)),
                "packet_sha256": _sha(packet_path),
                "reference_kind": packet["reference_outcome"]["kind"],
                "question_has_no_reference_payload_in_runtime_manifest": True,
            }
        )
    core_rows = [
        {
            "path": path,
            "frozen_blob": _git_blob(
                config["agent_core_commit"],
                path,
            ),
            "current_blob": _current_blob(path),
            "matches_frozen_commit": (
                _git_blob(config["agent_core_commit"], path)
                == _current_blob(path)
            ),
        }
        for path in FROZEN_CORE_FILES
    ]
    manifest_content = _csv_bytes(manifest_rows)
    report = {
        "evaluation_id": config["evaluation_id"],
        "generated_at": config["frozen_at"],
        "agent_core_commit": config["agent_core_commit"],
        "source_manifest_sha256": _sha(source_manifest),
        "question_uniqueness_audit_sha256": _sha(uniqueness_path),
        "question_construction_freeze_audit_sha256": _sha(
            construction_freeze_path
        ),
        "question_construction_freeze_valid": construction_freeze[
            "freeze_valid"
        ],
        "eligible_question_packet_count": len(eligible_rows),
        "agent_input_rows": len(manifest_rows),
        "process_family_count": len(
            {row["process_family"] for row in manifest_rows}
        ),
        "process_family_counts": {
            family: sum(
                row["process_family"] == family
                for row in manifest_rows
            )
            for family in sorted(
                {row["process_family"] for row in manifest_rows}
            )
        },
        "agent_core_files": core_rows,
        "question_packets": packet_rows,
        "runtime_manifest_contains_reference_values": False,
        "all_inputs_not_used_for_tuning": all(
            row["used_for_tuning"] is False
            for row in manifest_rows
        ),
        "formal_outputs_absent_before_run": (
            not output_root.exists() and not execution_audit.exists()
        ),
        "agent_input_manifest": config["agent_input_manifest"],
        "agent_input_manifest_sha256": hashlib.sha256(
            manifest_content
        ).hexdigest(),
        "used_for_tuning": False,
        "machine_provisional_reference_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "errors": errors,
        "freeze_valid": (
            not errors
            and len(manifest_rows) == len(eligible_rows)
            and len(manifest_rows) > 0
            and len(
                {row["process_family"] for row in manifest_rows}
            )
            == 6
            and construction_freeze["freeze_valid"] is True
            and all(
                row["matches_frozen_commit"] for row in core_rows
            )
            and not output_root.exists()
            and not execution_audit.exists()
        ),
        "claim_boundary": config["claim_boundary"],
    }
    _write_frozen(output_manifest, manifest_content)
    _write_frozen(
        output_audit,
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8"),
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
