from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = (
    ROOT / "results/evidence_readiness_v3/discovery_audit.json"
)
RETRIEVAL = (
    ROOT
    / "results/evidence_readiness_v3"
    / "retrieval_pilot_parse_audit.json"
)
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "sample_size_sensitivity.json"
)


def finite_population_proportion_sample(
    *,
    population: int,
    margin: float,
    confidence_z: float = 1.959963984540054,
    assumed_proportion: float = 0.5,
) -> int:
    numerator = (
        population
        * confidence_z**2
        * assumed_proportion
        * (1 - assumed_proportion)
    )
    denominator = (
        margin**2 * (population - 1)
        + confidence_z**2
        * assumed_proportion
        * (1 - assumed_proportion)
    )
    return math.ceil(numerator / denominator)


def build_plan() -> dict[str, Any]:
    discovery = json.loads(DISCOVERY.read_text(encoding="utf-8"))
    retrieval = json.loads(RETRIEVAL.read_text(encoding="utf-8"))
    population = int(discovery["candidate_count"])
    point_yield = float(retrieval["verified_fraction"])
    yield_low, yield_high = retrieval[
        "verified_fraction_wilson_95ci"
    ]
    rows = []
    for margin in [0.05, 0.075, 0.08, 0.10]:
        verified_required = finite_population_proportion_sample(
            population=population,
            margin=margin,
        )
        attempts_point = math.ceil(verified_required / point_yield)
        attempts_conservative = math.ceil(
            verified_required / yield_low
        )
        rows.append(
            {
                "target_margin_of_error": margin,
                "confidence_level": 0.95,
                "assumed_proportion": 0.5,
                "finite_candidate_population": population,
                "verified_fulltexts_required": verified_required,
                "retrieval_attempts_at_pilot_point_yield": attempts_point,
                "retrieval_attempts_at_pilot_lower_95ci_yield": (
                    attempts_conservative
                ),
                "point_yield_plan_fits_candidate_pool": (
                    attempts_point <= population
                ),
                "conservative_yield_plan_fits_candidate_pool": (
                    attempts_conservative <= population
                ),
            }
        )
    return {
        "planning_id": "evidence_readiness_sample_size_sensitivity_v1",
        "generated_at": "2026-07-16",
        "status": "planning_not_frozen",
        "candidate_population": population,
        "retrieval_pilot": {
            "attempted": retrieval["attempted"],
            "verified_pdf": retrieval["verified_pdf"],
            "point_yield": point_yield,
            "wilson_95ci": [yield_low, yield_high],
            "development_pilot_not_formal_sampling_frame": True,
        },
        "sensitivity_table": rows,
        "formal_sample_size_selected": None,
        "selection_requires": [
            "pre-specified precision for the primary readiness proportion",
            "formal full-text inclusion yield rather than metadata retrieval alone",
            "stratum representation across the six process families",
            "separate precision justification for unsafe acceptance in the expert subset"
        ],
        "interpretation": (
            "The table exposes the workload implied by several precision "
            "targets. It does not select a sample size. The 18-paper retrieval "
            "pilot is a development accessibility estimate, so its yield "
            "cannot by itself freeze the formal corpus size."
        ),
    }


def main() -> int:
    plan = build_plan()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
