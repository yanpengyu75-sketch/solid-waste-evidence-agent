from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path

from solid_waste_lci_agent.generic_evaluation import (
    flatten_agent_prediction,
    score_generic_fields,
    validate_completed_gold,
)
from solid_waste_lci_agent.generic_schema import AgentRunResult


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/corpus/formal_generic_evaluation_candidate_manifest.csv"
RUN_ROOT = ROOT / "results/formal_generic_evaluation_v1"
GOLD = (
    ROOT
    / "data/corpus/gold/generic_extraction_v1"
    / "blinded_reference_template.csv"
)
OUTPUT = RUN_ROOT / "evaluation"


def _slug(value: str) -> str:
    return value.replace("https://doi.org/", "").replace("/", "_")


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    scorer_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    papers = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    prediction_rows = []
    documents = {}
    unresolved_conflict_papers = set()
    missing_runs = []
    for paper in papers:
        result_path = RUN_ROOT / _slug(paper["paper_id"]) / "run_result.json"
        if not result_path.exists():
            missing_runs.append(paper["paper_id"])
            continue
        result = AgentRunResult.model_validate_json(
            result_path.read_text(encoding="utf-8")
        )
        documents[paper["paper_id"]] = result.document
        prediction_rows.extend(flatten_agent_prediction(paper, result))
        extraction = result.extraction
        if extraction is not None and any(
            conflict.resolution == "unresolved"
            for conflict in extraction.conflicts
        ):
            unresolved_conflict_papers.add(paper["paper_id"])
    _write_csv(OUTPUT / "machine_prediction_fields.csv", prediction_rows)
    gold_rows = list(csv.DictReader(GOLD.open(encoding="utf-8-sig")))
    gold_issues = validate_completed_gold(
        gold_rows,
        {paper["paper_id"] for paper in papers},
    )
    if missing_runs or gold_issues:
        report = {
            "status": (
                "blocked_pending_model_runs"
                if missing_runs
                else "blocked_pending_blinded_human_gold"
            ),
            "missing_model_runs": missing_runs,
            "gold_validation_issues": gold_issues,
            "machine_prediction_fields": len(prediction_rows),
            "scorer_commit": scorer_commit,
            "scoring_rules_frozen_before_gold": True,
            "gold_template_sha256": hashlib.sha256(
                GOLD.read_bytes()
            ).hexdigest(),
            "formal_rq1_supported": False,
            "interpretation": (
                "Machine predictions are exported separately. No metric is "
                "reported until the blinded human Gold is complete and "
                "passes validation."
            ),
        }
        (OUTPUT / "evaluation_audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    scored = score_generic_fields(
        gold_rows,
        prediction_rows,
        documents,
        unresolved_conflict_papers=unresolved_conflict_papers,
    )
    _write_csv(
        OUTPUT / "field_judgements.csv",
        scored["field_judgements"],
    )
    report = {
        "status": "complete",
        "papers": len(papers),
        "machine_prediction_fields": len(prediction_rows),
        "scorer_commit": scorer_commit,
        "scoring_rules_frozen_before_gold": True,
        "gold_file_sha256": hashlib.sha256(
            GOLD.read_bytes()
        ).hexdigest(),
        "metrics": scored["metrics"],
        "formal_rq1_supported": True,
    }
    (OUTPUT / "evaluation_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
