from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.corpus_study import (
    audit_corpus_study,
    load_paper_manifest,
    load_study_config,
    write_overlap_manifest,
)


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the frozen literature-to-predictive-model corpus design."
        )
    )
    parser.add_argument(
        "--config",
        default="configs/literature_to_model_study_v1.json",
    )
    parser.add_argument(
        "--output-dir",
        default="results/corpus_study_v1",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = (ROOT / args.config).resolve()
    output_dir = (ROOT / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    config = load_study_config(config_path)
    manifest_path = (ROOT / config["paper_manifest"]).resolve()
    rows = load_paper_manifest(manifest_path)
    report, overlap = audit_corpus_study(config, rows, root=ROOT)

    report_path = output_dir / "corpus_audit.json"
    overlap_path = output_dir / "annotation_overlap.csv"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_overlap_manifest(overlap, overlap_path)

    print(
        json.dumps(
            {
                "study_id": report["study_id"],
                "publication_eligible_papers": report[
                    "publication_eligible_papers"
                ],
                "papers_remaining": report["papers_remaining"],
                "gold_candidates": report["gold_candidates"],
                "gold_remaining": report["gold_remaining"],
                "errors": report["error_count"],
                "warnings": report["warning_count"],
                "ready_for_sealed_evaluation": report[
                    "ready_for_sealed_evaluation"
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"saved: {report_path}")
    print(f"saved: {overlap_path}")
    return 1 if report["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
