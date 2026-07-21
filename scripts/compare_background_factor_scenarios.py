from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt

from solid_waste_lci_agent.concrete_lca import rank_cases_by_grade
from solid_waste_lci_agent.factor_store import load_factor_dict


ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (ROOT / "data/raw/public_cases/shi2021_gpc_gold.json").read_text()
)
PAPER = json.loads(
    (ROOT / "data/raw/public_cases/shi2021_gpc_factors.json").read_text()
)


def hybrid_factors(registry_path: Path) -> dict:
    registry = load_factor_dict(registry_path, allowed_statuses=("published",))
    factors = json.loads(json.dumps(PAPER))
    factors["raw_material_kgco2e_per_kg"].update(
        {
            "coarse_aggregate": registry["coarse_aggregate_kgco2e_per_kg"],
            "fine_aggregate": registry["fine_aggregate_kgco2e_per_kg"],
            "sodium_hydroxide": registry[
                "sodium_hydroxide_kgco2e_per_kg"
            ],
            "sodium_silicate": registry[
                "sodium_silicate_kgco2e_per_kg"
            ],
        }
    )
    for key in factors["transport_kgco2e_per_tkm"]:
        factors["transport_kgco2e_per_tkm"][key] = registry[
            "transport_kgco2e_per_tkm"
        ]
    return factors


def main() -> None:
    scenarios = {
        "source_paper": PAPER,
        "ecoinvent_3_9_1_hybrid": hybrid_factors(
            ROOT / "data/factors/ecoinvent_3_9_1_cutoff_ipcc2021_factor_registry.csv"
        ),
        "ecoinvent_3_10_hybrid": hybrid_factors(
            ROOT / "data/factors/ecoinvent_3_10_cutoff_ipcc2021_factor_registry.csv"
        ),
    }
    long_rows = []
    for scenario_name, factors in scenarios.items():
        for row in rank_cases_by_grade(CASES, factors):
            long_rows.append(
                {
                    "scenario": scenario_name,
                    "mix_id": row["mix_id"],
                    "strength_grade": row["strength_grade"],
                    "partial_gwp_kgco2e_m3": row["partial_gwp_kgco2e_m3"],
                    "rank_within_grade": row["rank_within_grade"],
                    "largest_hotspot": max(
                        row["impact_breakdown"],
                        key=row["impact_breakdown"].get,
                    ),
                    "largest_hotspot_kgco2e_m3": max(
                        row["impact_breakdown"].values()
                    ),
                }
            )
    output_csv = ROOT / "results" / "background_factor_sensitivity_gpc.csv"
    with output_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(long_rows[0].keys()))
        writer.writeheader()
        writer.writerows(long_rows)

    grade_summary = {}
    for grade in sorted({row["strength_grade"] for row in long_rows}):
        grade_summary[grade] = {}
        for scenario_name in scenarios:
            group = [
                row
                for row in long_rows
                if row["strength_grade"] == grade
                and row["scenario"] == scenario_name
            ]
            best = min(group, key=lambda row: row["partial_gwp_kgco2e_m3"])
            grade_summary[grade][scenario_name] = {
                "best_mix": best["mix_id"],
                "best_partial_gwp_kgco2e_m3": best[
                    "partial_gwp_kgco2e_m3"
                ],
                "best_largest_hotspot": best["largest_hotspot"],
                "ranking_order": [
                    row["mix_id"]
                    for row in sorted(
                        group, key=lambda row: row["rank_within_grade"]
                    )
                ],
            }

    baseline_rows = {
        row["mix_id"]: row
        for row in long_rows
        if row["scenario"] == "source_paper"
    }
    decision_summary = {}
    for scenario_name in scenarios:
        if scenario_name == "source_paper":
            continue
        compared = [
            row for row in long_rows if row["scenario"] == scenario_name
        ]
        relative_changes = [
            (
                row["partial_gwp_kgco2e_m3"]
                / baseline_rows[row["mix_id"]]["partial_gwp_kgco2e_m3"]
                - 1
            )
            * 100
            for row in compared
        ]
        rank_shifts = [
            abs(
                row["rank_within_grade"]
                - baseline_rows[row["mix_id"]]["rank_within_grade"]
            )
            for row in compared
        ]
        hotspot_switches = [
            row["mix_id"]
            for row in compared
            if row["largest_hotspot"]
            != baseline_rows[row["mix_id"]]["largest_hotspot"]
        ]
        best_mix_changes = {
            grade: (
                grade_summary[grade][scenario_name]["best_mix"]
                != grade_summary[grade]["source_paper"]["best_mix"]
            )
            for grade in grade_summary
        }
        decision_summary[scenario_name] = {
            "mean_partial_gwp_change_pct": sum(relative_changes)
            / len(relative_changes),
            "min_partial_gwp_change_pct": min(relative_changes),
            "max_partial_gwp_change_pct": max(relative_changes),
            "cases_with_rank_change": sum(shift > 0 for shift in rank_shifts),
            "maximum_rank_shift": max(rank_shifts),
            "hotspot_switch_count": len(hotspot_switches),
            "hotspot_switch_mix_ids": hotspot_switches,
            "best_mix_changed_by_grade": best_mix_changes,
        }

    v39_rows = {
        row["mix_id"]: row
        for row in long_rows
        if row["scenario"] == "ecoinvent_3_9_1_hybrid"
    }
    v310_rows = [
        row
        for row in long_rows
        if row["scenario"] == "ecoinvent_3_10_hybrid"
    ]
    version_changes = [
        (
            row["partial_gwp_kgco2e_m3"]
            / v39_rows[row["mix_id"]]["partial_gwp_kgco2e_m3"]
            - 1
        )
        * 100
        for row in v310_rows
    ]
    summary = {
        "scope_note": (
            "Hybrid sensitivity replaces aggregate, NaOH, sodium-silicate "
            "and transport factors only. Fly-ash allocation and elevated "
            "curing remain as reported in the source-paper screening model."
        ),
        "grade_results": grade_summary,
        "decision_summary_vs_source_paper": decision_summary,
        "ecoinvent_3_10_vs_3_9_1": {
            "mean_partial_gwp_change_pct": sum(version_changes)
            / len(version_changes),
            "min_partial_gwp_change_pct": min(version_changes),
            "max_partial_gwp_change_pct": max(version_changes),
            "cases_with_rank_change": sum(
                row["rank_within_grade"]
                != v39_rows[row["mix_id"]]["rank_within_grade"]
                for row in v310_rows
            ),
            "hotspot_switch_count": sum(
                row["largest_hotspot"]
                != v39_rows[row["mix_id"]]["largest_hotspot"]
                for row in v310_rows
            ),
        },
    }
    output_json = ROOT / "results" / "background_factor_sensitivity_gpc.json"
    output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    scenario_styles = {
        "source_paper": ("Source paper", "#6B7280", "o"),
        "ecoinvent_3_9_1_hybrid": ("ecoinvent 3.9.1 hybrid", "#2F5597", "s"),
        "ecoinvent_3_10_hybrid": ("ecoinvent 3.10 hybrid", "#C55A11", "^"),
    }
    figure, axes = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
    for axis, grade in zip(axes, sorted(grade_summary)):
        grade_mix_ids = grade_summary[grade]["source_paper"]["ranking_order"]
        x = list(range(len(grade_mix_ids)))
        for scenario_name, (label, color, marker) in scenario_styles.items():
            scenario_rows = {
                row["mix_id"]: row
                for row in long_rows
                if row["scenario"] == scenario_name
                and row["strength_grade"] == grade
            }
            axis.plot(
                x,
                [
                    scenario_rows[mix_id]["partial_gwp_kgco2e_m3"]
                    for mix_id in grade_mix_ids
                ],
                label=label,
                color=color,
                marker=marker,
                linewidth=1.8,
            )
        axis.set_title(grade)
        axis.set_xticks(x, grade_mix_ids, rotation=30, ha="right")
        axis.grid(axis="y", alpha=0.25)
    axes[0].set_ylabel("Partial GWP (kg CO$_2$e m$^{-3}$)")
    handles, labels = axes[-1].get_legend_handles_labels()
    figure.legend(
        handles,
        labels,
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 1.04),
    )
    figure.tight_layout()
    output_figure = ROOT / "results" / "background_factor_sensitivity_gpc.png"
    figure.savefig(output_figure, dpi=220, bbox_inches="tight")
    plt.close(figure)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
