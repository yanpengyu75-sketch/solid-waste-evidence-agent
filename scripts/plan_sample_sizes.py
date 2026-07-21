from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.sample_size_planning import (
    build_sample_size_report,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/sample_size_planning_v1.json"
OUTPUT = ROOT / "results/sample_size_planning_v1"


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    report = build_sample_size_report(config)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "planning_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_csv(
        OUTPUT / "gold_precision_scenarios.csv",
        report["gold_precision_scenarios"],
    )
    _write_csv(
        OUTPUT / "screening_yield_scenarios.csv",
        report["screening_yield_scenarios"],
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "formal_sample_size_frozen": report[
                    "formal_sample_size_frozen"
                ],
                "gold_scenarios": len(
                    report["gold_precision_scenarios"]
                ),
                "screening_scenarios": len(
                    report["screening_yield_scenarios"]
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
