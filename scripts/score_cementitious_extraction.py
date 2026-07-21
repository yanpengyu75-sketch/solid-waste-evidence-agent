from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.cementitious_evaluation import (
    aggregate_extraction_scores,
    score_cementitious_extraction,
)
from solid_waste_lci_agent.cementitious_schema import (
    CementitiousPaperExtraction,
)
from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Score frozen predictions against human Gold."
    )
    parser.add_argument("--predictions-root", required=True, type=Path)
    parser.add_argument("--gold-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    scores = []
    blocked = []
    run_status_counts: dict[str, int] = {}
    for gold_path in sorted(args.gold_root.glob("*.json")):
        wrapper = json.loads(gold_path.read_text(encoding="utf-8"))
        if (
            wrapper.get("annotation_status") != "complete"
            or wrapper.get("extraction") is None
        ):
            blocked.append(wrapper.get("paper_id", gold_path.stem))
            continue
        paper_id = wrapper["paper_id"]
        prediction_path = (
            args.predictions_root
            / paper_id.replace("/", "_")
            / "extraction.json"
        )
        run_result_path = prediction_path.parent / "run_result.json"
        if not prediction_path.exists() or not run_result_path.exists():
            blocked.append(paper_id)
            continue
        run_result = json.loads(run_result_path.read_text(encoding="utf-8"))
        run_status = str(run_result.get("status", "unknown"))
        run_status_counts[run_status] = run_status_counts.get(run_status, 0) + 1
        gold = CementitiousPaperExtraction.model_validate(
            wrapper["extraction"]
        )
        prediction = CementitiousPaperExtraction.model_validate_json(
            prediction_path.read_text(encoding="utf-8")
        )
        source_path = Path(wrapper["source_path"])
        if not source_path.is_absolute():
            source_path = ROOT / source_path
        document = ingest_document(source_path)
        score = score_cementitious_extraction(
            prediction,
            gold,
            document=document,
        )
        score["run_status"] = run_status
        scores.append(score)
    report = {
        "status": "complete" if scores and not blocked else (
            "blocked_pending_gold"
        ),
        "blocked_paper_ids": blocked,
        "run_status_counts": run_status_counts,
        "completed_and_needs_review_are_separate": True,
        "aggregate": aggregate_extraction_scores(scores),
        "paper_scores": scores,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
