from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.cementitious_dataset import (
    collect_cementitious_rows,
)
from solid_waste_lci_agent.prediction_study import (
    normalize_prediction_frame,
    validate_prediction_table,
)
from solid_waste_lci_agent.sample_size_planning import wilson_interval


ROOT = Path(__file__).resolve().parents[1]
SOURCES = [
    {
        "batch": "unseen_v2",
        "manifest": ROOT / (
            "data/corpus/discovery/cementitious_v2/"
            "cementitious_unseen_v2_manifest.csv"
        ),
        "run_root": ROOT / "results/cementitious_unseen_v2",
    },
    {
        "batch": "checkpoint_v3",
        "manifest": ROOT / (
            "data/corpus/discovery/cementitious_v3_checkpoint/"
            "cementitious_checkpoint_v3_manifest.csv"
        ),
        "run_root": ROOT / "results/cementitious_checkpoint_v3",
    },
]
OUTPUT = ROOT / "results/cementitious_checkpoint_v3/combined_datasets"
CONFIG = ROOT / "configs/cementitious_checkpoint_v3_learning_curve.json"


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    columns = sorted({key for row in rows for key in row})
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=columns,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sources-config",
        default="",
        help=(
            "Optional JSON file containing sources, output_dir and "
            "learning_config. Defaults preserve checkpoint-v3 behavior."
        ),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    sources = SOURCES
    output = OUTPUT
    config_path = CONFIG
    if args.sources_config:
        source_config = json.loads(
            (ROOT / args.sources_config).read_text(encoding="utf-8")
        )
        sources = [
            {
                "batch": row["batch"],
                "manifest": ROOT / row["manifest"],
                "run_root": ROOT / row["run_root"],
            }
            for row in source_config["sources"]
        ]
        output = ROOT / source_config["output_dir"]
        config_path = ROOT / source_config["learning_config"]
    config = json.loads(config_path.read_text(encoding="utf-8"))
    enriched: list[dict] = []
    candidate_papers: set[str] = set()
    batch_audits = {}
    manifest_keys = {"paper_id": set(), "doi": set(), "sha256": set()}
    overlap = {"paper_id": [], "doi": [], "sha256": []}
    for source in sources:
        manifest_rows = list(
            csv.DictReader(source["manifest"].open(encoding="utf-8-sig"))
        )
        metadata = {row["paper_id"]: row for row in manifest_rows}
        for row in manifest_rows:
            for key in manifest_keys:
                value = str(row.get(key) or "").strip().lower()
                if value and value in manifest_keys[key]:
                    overlap[key].append(value)
                if value:
                    manifest_keys[key].add(value)
            candidate_papers.add(row["paper_id"])
        rows, method_audit = collect_cementitious_rows(
            source["run_root"],
            method="full_agent",
        )
        batch_audits[source["batch"]] = method_audit
        for row in rows:
            meta = metadata.get(str(row.get("paper_id", "")), {})
            enriched.append(
                {
                    **row,
                    "sequential_batch": source["batch"],
                    "selection_rank": meta.get("selection_rank", ""),
                    "journal": meta.get("journal", ""),
                    "year": meta.get("year", ""),
                    "waste_class": meta.get("waste_class", ""),
                    "author_group": meta.get("author_group", ""),
                    "human_inclusion_status": "not_assessed",
                    "candidate_dataset_status": (
                        "frozen_machine_extracted_not_human_gold"
                    ),
                }
            )
    if any(overlap.values()):
        raise ValueError(f"sequential batch overlap detected: {overlap}")
    model_ready = [row for row in enriched if bool(row.get("model_ready"))]
    output.mkdir(parents=True, exist_ok=True)
    _write_csv(output / "combined_agent_raw.csv", enriched)
    _write_csv(output / "combined_agent_model_ready.csv", model_ready)
    frame = normalize_prediction_frame(pd.DataFrame(model_ready))
    frame.to_csv(
        output / "combined_agent_model_ready_features.csv",
        index=False,
    )
    validation_rows = [
        issue.__dict__ for issue in validate_prediction_table(frame)
    ]
    _write_csv(output / "prediction_table_validation.csv", validation_rows)
    ready_papers = len({row["paper_id"] for row in model_ready})
    total_candidates = len(candidate_papers)
    lower, upper = wilson_interval(ready_papers, total_candidates)
    yield_rows = []
    for target in config["sample_size_targets_model_ready_papers"]:
        yield_rows.append(
            {
                "target_model_ready_papers": int(target),
                "candidate_pdfs_at_point_yield": math.ceil(
                    int(target) / (ready_papers / total_candidates)
                ),
                "candidate_pdfs_at_lower_yield_bound": math.ceil(
                    int(target) / lower
                ),
                "candidate_pdfs_at_upper_yield_bound": math.ceil(
                    int(target) / upper
                ),
            }
        )
    _write_csv(
        output / "observed_yield_sample_size_scenarios.csv",
        yield_rows,
    )
    audit = {
        "status": "sequential_machine_candidate_dataset_assembled",
        "formal_accuracy_validated": False,
        "downstream_utility_validated": False,
        "candidate_papers": total_candidates,
        "batch_audits": batch_audits,
        "compiled_rows": len(enriched),
        "model_ready_rows": len(model_ready),
        "model_ready_papers": ready_papers,
        "model_ready_paper_yield": ready_papers / total_candidates,
        "model_ready_paper_yield_wilson_95": [lower, upper],
        "manifest_overlap": overlap,
        "prediction_table_errors": [
            row for row in validation_rows if row["severity"] == "error"
        ],
        "prediction_feature_columns": len(frame.columns),
        "claim_boundary": config["claim_boundary"],
    }
    (output / "assembly_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not audit["prediction_table_errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
