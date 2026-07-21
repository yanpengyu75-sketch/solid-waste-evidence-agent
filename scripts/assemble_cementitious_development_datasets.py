from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.cementitious_adapter import METHODS
from solid_waste_lci_agent.cementitious_dataset import (
    collect_cementitious_rows,
)


ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / "results/cementitious_development"
OUTPUT = RUN_ROOT / "assembled_datasets"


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
    audit = {
        "status": "development_datasets_assembled",
        "formal_validation": False,
        "may_enter_prediction_study": False,
        "methods": {},
    }
    for method in sorted(METHODS):
        rows, method_audit = collect_cementitious_rows(
            RUN_ROOT,
            method=method,
        )
        _write_csv(OUTPUT / f"{method}_raw.csv", rows)
        if method == "full_agent":
            validated = [
                row for row in rows if bool(row.get("model_ready"))
            ]
            _write_csv(
                OUTPUT / "full_agent_validated.csv",
                validated,
            )
            method_audit["validated_rows"] = len(validated)
        audit["methods"][method] = method_audit
    (OUTPUT / "assembly_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
