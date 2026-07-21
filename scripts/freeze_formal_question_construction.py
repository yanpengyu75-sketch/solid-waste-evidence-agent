from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

try:
    from scripts.freeze_claim_external_challenge import FROZEN_CORE_FILES
except ModuleNotFoundError:
    from freeze_claim_external_challenge import FROZEN_CORE_FILES


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT
    / "configs/evidence_readiness_formal_question_construction_v1.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "formal_question_construction_freeze_audit.json"
)
QUESTION_BUILDER_FILES = (
    "src/solid_waste_lci_agent/question_packet.py",
    "src/solid_waste_lci_agent/question_uniqueness.py",
    "scripts/run_question_packet_builder.py",
    "scripts/build_question_packet_batch.py",
    "scripts/audit_question_packet_batch_uniqueness.py",
)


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


def main() -> int:
    config = _json(CONFIG)
    source = ROOT / config["source_manifest"]
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    development = (
        ROOT
        / "data/corpus/discovery/evidence_readiness_v3"
        / "question_packet_development_manifest.csv"
    )
    with development.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        development_rows = list(csv.DictReader(stream))
    agent_core_rows = [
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
    builder_rows = [
        {
            "path": path,
            "frozen_blob": _git_blob(
                config["question_builder_commit"],
                path,
            ),
            "current_blob": _current_blob(path),
            "matches_frozen_commit": (
                _git_blob(config["question_builder_commit"], path)
                == _current_blob(path)
            ),
        }
        for path in QUESTION_BUILDER_FILES
    ]
    formal_ids = {row["paper_id"] for row in rows}
    formal_dois = {row["doi"].casefold() for row in rows}
    development_ids = {
        row["paper_id"] for row in development_rows
    }
    development_dois = {
        row["doi"].casefold() for row in development_rows
    }
    packet_root = ROOT / config["formal_packet_root"]
    batch_audit = ROOT / config["formal_batch_audit"]
    uniqueness_audit = ROOT / config["formal_uniqueness_audit"]
    report = {
        "protocol_id": config["protocol_id"],
        "generated_at": config["frozen_at"],
        "source_manifest": config["source_manifest"],
        "source_manifest_sha256": _sha(source),
        "source_manifest_rows": len(rows),
        "expected_rows": config["source_manifest_expected_rows"],
        "process_family_count": len(
            {row["process_family"] for row in rows}
        ),
        "formal_development_paper_id_overlap": sorted(
            formal_ids & development_ids
        ),
        "formal_development_doi_overlap": sorted(
            formal_dois & development_dois
        ),
        "all_sources_not_used_for_tuning": all(
            row["used_for_tuning"] == "False" for row in rows
        ),
        "all_sources_pending_anchor_precheck": all(
            row["formal_eligibility_status"]
            == "verified_pdf_and_parsed_pending_anchor_precheck"
            for row in rows
        ),
        "agent_core_commit": config["agent_core_commit"],
        "question_builder_commit": config[
            "question_builder_commit"
        ],
        "agent_core_files": agent_core_rows,
        "question_builder_files": builder_rows,
        "formal_outputs_absent_before_run": (
            not packet_root.exists()
            and not batch_audit.exists()
            and not uniqueness_audit.exists()
        ),
        "used_for_tuning": False,
        "machine_provisional_not_gold": True,
        "formal_accuracy_claim_allowed": False,
        "freeze_valid": (
            len(rows) == int(config["source_manifest_expected_rows"])
            and not (formal_ids & development_ids)
            and not (formal_dois & development_dois)
            and all(
                row["matches_frozen_commit"]
                for row in [*agent_core_rows, *builder_rows]
            )
            and all(
                row["used_for_tuning"] == "False" for row in rows
            )
            and not packet_root.exists()
            and not batch_audit.exists()
            and not uniqueness_audit.exists()
        ),
        "claim_boundary": config["claim_boundary"],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
