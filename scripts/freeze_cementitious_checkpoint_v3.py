from __future__ import annotations

import argparse
import csv
import json
import subprocess
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.formal_cementitious import (
    audit_formal_candidate_manifest,
    freeze_formal_candidates,
    merge_role_keys,
)


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "data/corpus/discovery/cementitious_v3_checkpoint"
RECOVERY = DISCOVERY / "open_pdf_recovery_manifest.csv"
METADATA = DISCOVERY / "open_pdf_queue.csv"
OUTPUT = DISCOVERY / "cementitious_checkpoint_v3_manifest.csv"
AUDIT = DISCOVERY / "cementitious_checkpoint_v3_audit.json"
SEED = 20260715

FORBIDDEN = [
    ROOT / "data/corpus/discovery/cementitious_v1/candidate_metadata.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/formal_cementitious_candidate_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/cementitious_extraction_development_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/screening_development_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/screening_validation_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v2/cementitious_adaptation_v2_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v2/cementitious_unseen_v2_manifest.csv",
    ROOT / "data/corpus/development_seed_manifest.csv",
    ROOT / "data/corpus/generic_extraction_benchmark_manifest.csv",
    ROOT / "data/corpus/formal_generic_evaluation_candidate_manifest.csv",
]


def _read(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open(encoding="utf-8-sig")))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-candidates", type=int, default=160)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    recovery_rows = []
    for row in _read(RECOVERY):
        row["_recovery_manifest"] = str(RECOVERY.relative_to(ROOT))
        recovery_rows.append(row)
    forbidden = merge_role_keys(
        [_read(path) for path in FORBIDDEN if path.exists()],
        root=ROOT,
    )
    frozen_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    rows, freeze_audit = freeze_formal_candidates(
        recovery_rows,
        _read(METADATA),
        root=ROOT,
        forbidden=forbidden,
        frozen_code_commit=frozen_commit,
        seed=SEED,
    )
    available = len(rows)
    if args.max_candidates > 0:
        rows = rows[: args.max_candidates]
        for rank, row in enumerate(rows, start=1):
            row["selection_rank"] = rank
    if not rows:
        raise ValueError("no fresh byte-verified PDFs remain")
    for row in rows:
        row.update(
            {
                "role": "cementitious_checkpoint_v3",
                "human_inclusion_status": "not_assessed",
                "used_for_tuning": "false",
                "may_modify_adapter": "false",
                "may_support_claim_before_gold": "false",
                "gold_status": "not_annotated",
                "agent_run_status": "not_run",
                "notes": (
                    "Sequential frozen checkpoint candidate. No adapter "
                    "change, human inclusion, Gold or accuracy claim is "
                    "permitted within this batch."
                ),
            }
        )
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
    selected_waste_counts = Counter(row["waste_class"] for row in rows)
    selected_retrieval_counts = Counter(
        row["retrieval_method"] for row in rows
    )
    report = {
        **freeze_audit,
        "available_fresh_verified_candidates": available,
        "selected_candidates": len(rows),
        "maximum_candidates_requested": args.max_candidates,
        "waste_class_counts": dict(sorted(selected_waste_counts.items())),
        "retrieval_method_counts": dict(
            sorted(selected_retrieval_counts.items())
        ),
        "manifest": str(OUTPUT.relative_to(ROOT)),
        "manifest_audit": manifest_audit,
        "role_boundary": (
            "Sequential unseen extraction checkpoint under unchanged "
            "cementitious adapter; no formal accuracy or downstream utility "
            "claim before later human Gold."
        ),
    }
    AUDIT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if manifest_audit["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
