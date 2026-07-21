from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path

from solid_waste_lci_agent.formal_cementitious import (
    audit_formal_candidate_manifest,
    freeze_formal_candidates,
    merge_role_keys,
)


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v1"
RECOVERY_MANIFESTS = [
    DISCOVERY / "open_pdf_recovery_manifest.csv",
    DISCOVERY / "open_pdf_secondary_recovery_manifest.csv",
]
METADATA_FILES = [
    DISCOVERY / "open_pdf_queue.csv",
    DISCOVERY / "open_pdf_secondary_queue.csv",
]
FORBIDDEN_MANIFESTS = [
    DISCOVERY / "screening_development_manifest.csv",
    DISCOVERY / "screening_validation_manifest.csv",
    DISCOVERY / "cementitious_extraction_development_manifest.csv",
    ROOT / "data/corpus/development_seed_manifest.csv",
    ROOT / "data/corpus/generic_extraction_benchmark_manifest.csv",
    ROOT / "data/corpus/formal_generic_evaluation_candidate_manifest.csv",
]
OUTPUT = DISCOVERY / "formal_cementitious_candidate_manifest.csv"
AUDIT = DISCOVERY / "formal_cementitious_candidate_audit.json"
SEED = 20260714


def _read(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open(encoding="utf-8-sig")))


def main() -> int:
    frozen_code_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    recovery_rows = []
    for path in RECOVERY_MANIFESTS:
        for row in _read(path):
            row["_recovery_manifest"] = str(path.relative_to(ROOT))
            recovery_rows.append(row)
    metadata_rows = [
        row
        for path in METADATA_FILES
        for row in _read(path)
    ]
    forbidden = merge_role_keys(
        [_read(path) for path in FORBIDDEN_MANIFESTS],
        root=ROOT,
    )
    rows, freeze_audit = freeze_formal_candidates(
        recovery_rows,
        metadata_rows,
        root=ROOT,
        forbidden=forbidden,
        frozen_code_commit=frozen_code_commit,
        seed=SEED,
    )
    if not rows:
        raise ValueError("no formal cementitious candidates remain")
    columns = [
        "selection_rank",
        "paper_id",
        "doi",
        "title",
        "journal",
        "year",
        "waste_class",
        "author_group",
        "relevance_score",
        "source_path",
        "sha256",
        "retrieval_method",
        "recovery_manifest",
        "selection_rank_key",
        "selection_basis",
        "role",
        "human_inclusion_status",
        "used_for_tuning",
        "may_modify_adapter",
        "may_support_claim_before_gold",
        "frozen_before_agent_run",
        "frozen_code_commit",
        "gold_status",
        "agent_run_status",
        "notes",
    ]
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=columns,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    manifest_audit = audit_formal_candidate_manifest(
        rows,
        root=ROOT,
        forbidden=forbidden,
    )
    report = {
        **freeze_audit,
        "manifest": str(OUTPUT.relative_to(ROOT)),
        "manifest_audit": manifest_audit,
    }
    AUDIT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if manifest_audit["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
