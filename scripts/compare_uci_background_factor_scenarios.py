from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from solid_waste_lci_agent.factor_store import load_factor_dict


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "external" / "uci_concrete" / "Concrete_Data.xlsx"
COMPONENTS = [
    "cement",
    "slag",
    "fly_ash",
    "water",
    "superplasticizer",
    "coarse_aggregate",
    "fine_aggregate",
]


def scenario_factors(registry_path: Path) -> dict[str, float]:
    registry = load_factor_dict(registry_path, allowed_statuses=("published",))
    return {
        "cement": registry["portland_cement_kgco2e_per_kg"],
        "slag": registry["ggbfs_kgco2e_per_kg"],
        "fly_ash": 0.0,
        "water": registry["water_kgco2e_per_kg"],
        "superplasticizer": registry[
            "superplasticizer_kgco2e_per_kg"
        ],
        "coarse_aggregate": registry[
            "coarse_aggregate_kgco2e_per_kg"
        ],
        "fine_aggregate": registry["fine_aggregate_kgco2e_per_kg"],
    }


def main() -> None:
    frame = pd.read_excel(SOURCE)
    frame.columns = [
        "cement",
        "slag",
        "fly_ash",
        "water",
        "superplasticizer",
        "coarse_aggregate",
        "fine_aggregate",
        "age_days",
        "strength_mpa",
    ]
    frame.insert(0, "source_row", frame.index)
    frame["case_id"] = [f"UCI_{index:04d}" for index in frame.index]
    frame["waste_binder_fraction"] = (
        (frame["slag"] + frame["fly_ash"])
        / (frame["cement"] + frame["slag"] + frame["fly_ash"]).replace(
            0, float("nan")
        )
    )
    frame["qualified"] = (
        (frame["strength_mpa"] >= 40)
        & ((frame["slag"] + frame["fly_ash"]) > 0)
    )
    frame["strength_band"] = pd.cut(
        frame["strength_mpa"],
        bins=[40, 50, 60, float("inf")],
        labels=["40-50 MPa", "50-60 MPa", ">=60 MPa"],
        right=False,
    )

    scenarios = {
        "ecoinvent_3_9_1": scenario_factors(
            ROOT
            / "data"
            / "factors"
            / "ecoinvent_3_9_1_cutoff_ipcc2021_factor_registry.csv"
        ),
        "ecoinvent_3_10": scenario_factors(
            ROOT
            / "data"
            / "factors"
            / "ecoinvent_3_10_cutoff_ipcc2021_factor_registry.csv"
        ),
    }

    long_frames = []
    ranked_by_scenario = {}
    for scenario, factors in scenarios.items():
        result = frame.copy()
        result["scenario"] = scenario
        result["raw_material_gwp_kgco2e_m3"] = sum(
            result[component] * factors[component]
            for component in COMPONENTS
        )
        qualified = result[result["qualified"]].copy()
        qualified = qualified.sort_values(
            ["raw_material_gwp_kgco2e_m3", "waste_binder_fraction"],
            ascending=[True, False],
        )
        qualified["rank"] = range(1, len(qualified) + 1)
        ranked_by_scenario[scenario] = qualified
        long_frames.append(qualified)

    long = pd.concat(long_frames, ignore_index=True)
    output_csv = (
        ROOT / "results" / "uci_background_factor_sensitivity.csv"
    )
    long[
        [
            "scenario",
            "rank",
            "case_id",
            "source_row",
            "strength_mpa",
            "strength_band",
            "age_days",
            "waste_binder_fraction",
            "raw_material_gwp_kgco2e_m3",
            *COMPONENTS,
        ]
    ].to_csv(output_csv, index=False)

    summary = {
        "source_rows": len(frame),
        "qualified_ge_40mpa_with_slag_or_fly_ash": int(
            frame["qualified"].sum()
        ),
        "scope_note": (
            "Raw-material screening only. Fly ash is assigned zero upstream "
            "burden under a cut-off by-product scenario; transport, mixing, "
            "curing and end-of-life are excluded. The superplasticizer "
            "dataset is a chemical proxy because the UCI source does not "
            "identify the admixture chemistry."
        ),
        "scenarios": {},
    }
    for scenario, ranked in ranked_by_scenario.items():
        best_by_band = {}
        for band in ["40-50 MPa", "50-60 MPa", ">=60 MPa"]:
            group = ranked[ranked["strength_band"] == band]
            if group.empty:
                continue
            best = group.iloc[0]
            best_by_band[band] = {
                "case_id": best["case_id"],
                "strength_mpa": float(best["strength_mpa"]),
                "age_days": int(best["age_days"]),
                "waste_binder_fraction": float(
                    best["waste_binder_fraction"]
                ),
                "raw_material_gwp_kgco2e_m3": float(
                    best["raw_material_gwp_kgco2e_m3"]
                ),
            }
        best = ranked.iloc[0]
        summary["scenarios"][scenario] = {
            "best_case_id": best["case_id"],
            "best_strength_mpa": float(best["strength_mpa"]),
            "best_waste_binder_fraction": float(
                best["waste_binder_fraction"]
            ),
            "best_raw_material_gwp_kgco2e_m3": float(
                best["raw_material_gwp_kgco2e_m3"]
            ),
            "top_20_case_ids": ranked.head(20)["case_id"].tolist(),
            "best_by_strength_band": best_by_band,
        }

    v39 = ranked_by_scenario["ecoinvent_3_9_1"].set_index("case_id")
    v310 = ranked_by_scenario["ecoinvent_3_10"].set_index("case_id")
    shared_ids = v39.index.intersection(v310.index)
    rank_shift = (v310.loc[shared_ids, "rank"] - v39.loc[shared_ids, "rank"]).abs()
    top20_v39 = set(v39.nsmallest(20, "rank").index)
    top20_v310 = set(v310.nsmallest(20, "rank").index)
    gwp_change = (
        v310.loc[shared_ids, "raw_material_gwp_kgco2e_m3"]
        / v39.loc[shared_ids, "raw_material_gwp_kgco2e_m3"]
        - 1
    ) * 100
    summary["version_comparison"] = {
        "best_case_changed": (
            summary["scenarios"]["ecoinvent_3_9_1"]["best_case_id"]
            != summary["scenarios"]["ecoinvent_3_10"]["best_case_id"]
        ),
        "cases_with_rank_change": int((rank_shift > 0).sum()),
        "maximum_rank_shift": int(rank_shift.max()),
        "top_20_overlap_count": len(top20_v39 & top20_v310),
        "mean_gwp_change_pct": float(gwp_change.mean()),
        "min_gwp_change_pct": float(gwp_change.min()),
        "max_gwp_change_pct": float(gwp_change.max()),
    }
    output_json = (
        ROOT / "results" / "uci_background_factor_sensitivity.json"
    )
    output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
