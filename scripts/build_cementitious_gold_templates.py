from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build blank human Gold templates without model output."
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "data/corpus/corpus_manifest_template.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "data/corpus/gold/cementitious_v1",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows = list(csv.DictReader(args.manifest.open(encoding="utf-8-sig")))
    candidates = [
        row
        for row in rows
        if row.get("gold_candidate", "").casefold() == "true"
    ]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for row in candidates:
        output = args.output_dir / (
            row["paper_id"].replace("/", "_") + ".json"
        )
        if output.exists():
            continue
        output.write_text(
            json.dumps(
                {
                    "paper_id": row["paper_id"],
                    "source_path": row["source_path"],
                    "annotation_status": "not_started",
                    "annotator_id": "",
                    "annotation_date": "",
                    "extraction": None,
                    "notes": (
                        "Fill from the source paper without viewing Agent "
                        "predictions. This file is evaluation-only."
                    ),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    print(f"gold templates created or retained: {len(candidates)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
