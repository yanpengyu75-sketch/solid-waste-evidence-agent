from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.cementitious_dataset import (
    collect_cementitious_rows,
)
from solid_waste_lci_agent.formal_cementitious import assert_frozen_pipeline
from solid_waste_lci_agent.prediction_study import (
    normalize_prediction_frame,
    validate_prediction_table,
)
from solid_waste_lci_agent.sample_size_planning import wilson_interval


ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / "results/cementitious_unseen_v2"
OUTPUT = RUN_ROOT / "assembled_datasets"
MANIFEST = ROOT / "data/corpus/discovery/cementitious_v2/cementitious_unseen_v2_manifest.csv"
CONFIG = ROOT / "configs/cementitious_learning_curve_unseen_v2.json"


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


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    manifest_rows = list(
        csv.DictReader(MANIFEST.open(encoding="utf-8-sig"))
    )
    frozen_commits = {row["frozen_code_commit"] for row in manifest_rows}
    if len(frozen_commits) != 1:
        raise ValueError("unseen manifest has multiple frozen commits")
    assert_frozen_pipeline(root=ROOT, commit=next(iter(frozen_commits)))
    metadata = {row["paper_id"]: row for row in manifest_rows}
    rows, method_audit = collect_cementitious_rows(
        RUN_ROOT,
        method="full_agent",
    )
    enriched = []
    for row in rows:
        meta = metadata.get(str(row.get("paper_id", "")), {})
        enriched.append(
            {
                **row,
                "selection_rank": meta.get("selection_rank", ""),
                "journal": meta.get("journal", ""),
                "year": meta.get("year", ""),
                "waste_class": meta.get("waste_class", ""),
                "author_group": meta.get("author_group", ""),
                "human_inclusion_status": "not_assessed",
                "candidate_dataset_status": (
                    "frozen_unseen_machine_extracted_not_human_gold"
                ),
            }
        )
    model_ready = [
        row for row in enriched if bool(row.get("model_ready"))
    ]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    _write_csv(OUTPUT / "full_agent_raw.csv", enriched)
    _write_csv(OUTPUT / "full_agent_model_ready.csv", model_ready)
    frame = normalize_prediction_frame(pd.DataFrame(model_ready))
    feature_path = OUTPUT / "full_agent_model_ready_features.csv"
    frame.to_csv(feature_path, index=False)
    validation = validate_prediction_table(frame)
    validation_rows = [issue.__dict__ for issue in validation]
    _write_csv(OUTPUT / "prediction_table_validation.csv", validation_rows)
    candidate_papers = len(manifest_rows)
    ready_papers = len({row["paper_id"] for row in model_ready})
    lower, upper = wilson_interval(ready_papers, candidate_papers)
    yield_rows = []
    for target in config["sample_size_targets_model_ready_papers"]:
        yield_rows.append(
            {
                "target_model_ready_papers": int(target),
                "candidate_pdfs_at_point_yield": math.ceil(
                    int(target) / (ready_papers / candidate_papers)
                ),
                "candidate_pdfs_at_lower_yield_bound": math.ceil(
                    int(target) / lower
                ),
                "candidate_pdfs_at_upper_yield_bound": math.ceil(
                    int(target) / upper
                ),
            }
        )
    _write_csv(OUTPUT / "observed_yield_sample_size_scenarios.csv", yield_rows)
    audit = {
        "status": "unseen_machine_candidate_dataset_assembled",
        "formal_accuracy_validated": False,
        "downstream_utility_validated": False,
        "candidate_papers": candidate_papers,
        "status_counts": method_audit["status_counts"],
        "compiled_rows": len(enriched),
        "model_ready_rows": len(model_ready),
        "model_ready_papers": ready_papers,
        "model_ready_paper_yield": ready_papers / candidate_papers,
        "model_ready_paper_yield_wilson_95": [lower, upper],
        "prediction_table_errors": [
            row for row in validation_rows if row["severity"] == "error"
        ],
        "prediction_feature_columns": len(frame.columns),
        "claim_boundary": config["claim_boundary"],
    }
    (OUTPUT / "assembly_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if not audit["prediction_table_errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
