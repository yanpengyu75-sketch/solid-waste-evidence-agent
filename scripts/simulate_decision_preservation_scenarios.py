from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.decision_preservation_validation import (
    SyntheticAccuracyScenario,
    build_synthetic_accuracy_scenario,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_preservation_validation_v1.json"


def _write_detail_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    output_root = ROOT / config["synthetic_results_policy"][
        "output_root"
    ]
    scenarios = [
        SyntheticAccuracyScenario(
            scenario_id="user_one_error_in_34",
            sample_size=34,
            error_count=1,
            requested_accuracy_label=0.98,
        ),
        SyntheticAccuracyScenario(
            scenario_id="exact_98_percent",
            sample_size=50,
            error_count=1,
            requested_accuracy_label=0.98,
        ),
    ]
    summaries = []
    for scenario in scenarios:
        result = build_synthetic_accuracy_scenario(scenario)
        scenario_dir = output_root / scenario.scenario_id
        scenario_dir.mkdir(parents=True, exist_ok=True)
        result_path = scenario_dir / "synthetic_evaluation.json"
        result_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _write_detail_csv(
            scenario_dir / "synthetic_items.csv",
            result["details"],
        )
        summaries.append(
            {
                "scenario_id": scenario.scenario_id,
                "sample_size": scenario.sample_size,
                "error_count": scenario.error_count,
                "observed_accuracy": result["observed_accuracy"],
                "observed_error_rate": result["observed_error_rate"],
                "requested_accuracy_label": (
                    scenario.requested_accuracy_label
                ),
                "requested_label_matches_observed": result[
                    "requested_label_matches_observed"
                ],
                "artifact_class": result["artifact_class"],
                "empirical_status": result["empirical_status"],
                "paper_claim_status": result["paper_claim_status"],
                "result_path": str(result_path.relative_to(ROOT)),
            }
        )
    audit = {
        "audit_id": "decision_preservation_synthetic_scenarios_v1",
        "generated_at": config["designed_at"],
        "scenario_count": len(summaries),
        "scenarios": summaries,
        "required_labels": config["synthetic_results_policy"][
            "required_labels"
        ],
        "all_synthetic_only": all(
            item["artifact_class"] == "synthetic_only"
            and item["empirical_status"] == "not_empirical"
            and item["paper_claim_status"] == "not_for_paper_claim"
            for item in summaries
        ),
        "paper_interpretation": (
            "These scenarios validate evaluator arithmetic and future figure "
            "layouts only. They cannot replace frozen Agent execution or an "
            "independent Reference."
        ),
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "simulation_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["all_synthetic_only"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
