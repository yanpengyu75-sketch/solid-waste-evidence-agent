from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

from solid_waste_lci_agent.formal_cementitious import (
    classify_cementitious_failure,
)


ROOT = Path(__file__).resolve().parents[1]
FORMAL_MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "formal_cementitious_candidate_manifest.csv"
)
FORMAL_RESULTS = ROOT / "results/cementitious_formal_candidates"
OUTPUT = (
    ROOT
    / "data/corpus/discovery/cementitious_v2"
    / "cementitious_adaptation_v2_manifest.csv"
)
AUDIT = (
    ROOT
    / "data/corpus/discovery/cementitious_v2"
    / "cementitious_adaptation_v2_audit.json"
)
TARGETS = {
    "transport_embedded_null": 2,
    "numeric_schema_validation": 6,
    "model_timeout": 4,
}


def _slug(value: str) -> str:
    return (
        value.replace("https://doi.org/", "")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
    )


def main() -> int:
    formal = {
        row["paper_id"]: row
        for row in csv.DictReader(
            FORMAL_MANIFEST.open(encoding="utf-8-sig")
        )
    }
    by_failure: dict[str, list[dict[str, str]]] = defaultdict(list)
    for paper_id, row in formal.items():
        result_path = (
            FORMAL_RESULTS / _slug(paper_id) / "full_agent/run_result.json"
        )
        if not result_path.exists():
            continue
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if result["status"] != "failed":
            continue
        failure = classify_cementitious_failure(
            result.get("review_items") or []
        )
        by_failure[failure].append(
            {
                **row,
                "baseline_failure_mode": failure,
                "baseline_run_result": str(result_path.relative_to(ROOT)),
            }
        )
    selected = []
    for failure, target in TARGETS.items():
        choices = sorted(
            by_failure.get(failure, []),
            key=lambda row: row["paper_id"],
        )
        if len(choices) < target:
            raise ValueError(
                f"not enough {failure} cases: {len(choices)} < {target}"
            )
        selected.extend(choices[:target])
    frozen_code_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    selected.sort(
        key=lambda row: (
            row["baseline_failure_mode"],
            row["paper_id"],
        )
    )
    rows = []
    for rank, row in enumerate(selected, start=1):
        source = ROOT / row["source_path"]
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != row["sha256"]:
            raise ValueError(f"source hash changed: {row['paper_id']}")
        rows.append(
            {
                "adaptation_rank": rank,
                "paper_id": row["paper_id"],
                "doi": row["doi"],
                "title": row["title"],
                "source_path": row["source_path"],
                "sha256": row["sha256"],
                "baseline_failure_mode": row[
                    "baseline_failure_mode"
                ],
                "baseline_run_result": row["baseline_run_result"],
                "role": "cementitious_adaptation_v2",
                "used_for_adaptation": "true",
                "eligible_for_unseen_v2": "false",
                "eligible_for_gold": "false",
                "frozen_code_commit": frozen_code_commit,
                "notes": (
                    "Selected from frozen-v1 failures to test a declared "
                    "repair; never eligible for unseen or Gold claims"
                ),
            }
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    audit = {
        "status": "adaptation_v2_frozen",
        "papers": len(rows),
        "target_failure_modes": TARGETS,
        "frozen_code_commit": frozen_code_commit,
        "formal_or_unseen_evidence": False,
    }
    AUDIT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
