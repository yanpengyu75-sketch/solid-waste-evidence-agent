from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.cementitious_adapter import METHODS
from solid_waste_lci_agent.cementitious_dataset import (
    collect_cementitious_rows,
)
from solid_waste_lci_agent.formal_cementitious import (
    assert_frozen_pipeline,
)
from solid_waste_lci_agent.prediction_study import (
    normalize_prediction_frame,
)


ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / "results/cementitious_formal_candidates"
OUTPUT = RUN_ROOT / "assembled_datasets"
MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "formal_cementitious_candidate_manifest.csv"
)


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
    OUTPUT.mkdir(parents=True, exist_ok=True)
    manifest_rows = list(
        csv.DictReader(MANIFEST.open(encoding="utf-8-sig"))
    )
    frozen_commits = {row["frozen_code_commit"] for row in manifest_rows}
    if len(frozen_commits) != 1:
        raise ValueError("candidate manifest has multiple frozen commits")
    assert_frozen_pipeline(
        root=ROOT,
        commit=next(iter(frozen_commits)),
    )
    metadata = {row["paper_id"]: row for row in manifest_rows}
    audit = {
        "status": "formal_machine_candidate_datasets_assembled",
        "formal_accuracy_validated": False,
        "downstream_utility_validated": False,
        "methods": {},
    }
    for method in sorted(METHODS):
        rows, method_audit = collect_cementitious_rows(
            RUN_ROOT,
            method=method,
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
                    "human_inclusion_status": meta.get(
                        "human_inclusion_status",
                        "not_assessed",
                    ),
                    "candidate_dataset_status": (
                        "machine_extracted_not_human_gold"
                    ),
                }
            )
        _write_csv(OUTPUT / f"{method}_raw.csv", enriched)
        model_ready = [
            row for row in enriched if bool(row.get("model_ready"))
        ]
        _write_csv(OUTPUT / f"{method}_model_ready.csv", model_ready)
        method_audit["model_ready_rows"] = len(model_ready)
        method_audit["model_ready_papers"] = len(
            {row["paper_id"] for row in model_ready}
        )
        if method == "full_agent" and model_ready:
            frame = normalize_prediction_frame(
                pd.DataFrame(model_ready)
            )
            frame.to_csv(
                OUTPUT / "full_agent_model_ready_features.csv",
                index=False,
            )
            method_audit["prediction_feature_columns"] = len(
                frame.columns
            )
        audit["methods"][method] = method_audit
    (OUTPUT / "assembly_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
