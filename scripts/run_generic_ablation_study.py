from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.generic_ablation import (
    evaluate_ablation_variants,
    validate_ablation_table,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/generic_ablation_study_v1.json"
OUTPUT = ROOT / "results/generic_ablation_v1/ablation_results.json"


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    source = ROOT / config["required_field_judgement_table"]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        report = {
            "status": "blocked_pending_generic_gold_field_judgements",
            "claim_scope": config["claim_scope"],
            "does_not_establish": config["does_not_establish"],
            "required_input": str(source.relative_to(ROOT)),
        }
        OUTPUT.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    frame = pd.read_csv(source)
    issues = validate_ablation_table(frame)
    report = {
        "status": "complete" if not issues else "failed_input_validation",
        "claim_scope": config["claim_scope"],
        "does_not_establish": config["does_not_establish"],
        "input_issues": issues,
        "variants": (
            evaluate_ablation_variants(frame, config["variants"])
            if not issues
            else []
        ),
    }
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
