from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from solid_waste_lci_agent.copper_slag_lca import (
    CopperSlagScenario,
    break_even_copper_allocation_fraction,
    break_even_processing_kwh_per_kg,
    break_even_slag_transport_km,
    compute_multi_impact,
    impact_totals,
    qualifies,
)
from solid_waste_lci_agent.factor_store import (
    load_multi_impact_factor_dict,
)


ROOT = Path(__file__).resolve().parents[1]
SILVA_CASES = json.loads(
    (
        ROOT
        / "data/raw/public_cases/copper_slag_performance_2023/gold.json"
    ).read_text()
)
DE_PEDRO_CASES = json.loads(
    (
        ROOT
        / "data/raw/public_cases/copper_slag_2023/gold.json"
    ).read_text()
)
IMPACT_LABELS = {
    "gwp100": "GWP100",
    "adp_fossil": "ADP fossil",
    "htp_inf": "HTP",
    "adp_elements": "ADP elements",
}
IMPACT_UNITS = {
    "gwp100": "kg CO$_2$e m$^{-3}$",
    "adp_fossil": "MJ m$^{-3}$",
    "htp_inf": "kg 1,4-DCB eq m$^{-3}$",
    "adp_elements": "kg Sb eq m$^{-3}$",
}


def load_factors(version: str) -> dict[str, dict[str, float]]:
    path = (
        ROOT
        / "data/factors"
        / f"{version}_cutoff_cml_v4_8_factor_registry.csv"
    )
    return load_multi_impact_factor_dict(
        path, allowed_statuses=("published", "scenario_only")
    )


def relative_changes(
    cases: list[dict],
    factors: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
) -> dict[str, dict[str, float]]:
    reference = next(
        case
        for case in cases
        if float(case["copper_slag_kg_m3"]) == 0
    )
    reference_totals = impact_totals(
        compute_multi_impact(reference, factors, scenario)
    )
    changes = {}
    for case in cases:
        totals = impact_totals(
            compute_multi_impact(case, factors, scenario)
        )
        changes[case["mix_id"]] = {
            impact_key: (
                (totals[impact_key] / reference_totals[impact_key] - 1)
                * 100
            )
            for impact_key in totals
        }
    return changes


def choose_lowest_gwp(
    cases: list[dict],
    factors: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
    qualification: dict,
    *,
    waste_only: bool = False,
) -> dict | None:
    feasible = [
        case
        for case in cases
        if qualifies(case, **qualification)
        and (
            not waste_only
            or float(case["copper_slag_kg_m3"]) > 0
        )
    ]
    if not feasible:
        return None
    return min(
        feasible,
        key=lambda case: impact_totals(
            compute_multi_impact(case, factors, scenario)
        )["gwp100"],
    )


def main() -> None:
    factors_by_version = {
        "ecoinvent_3_9_1": load_factors("ecoinvent_3_9_1"),
        "ecoinvent_3_10": load_factors("ecoinvent_3_10"),
    }
    scenarios = {
        "cut_off_zero_burden": CopperSlagScenario(
            name="cut_off_zero_burden"
        ),
        "reported_recycling_only": CopperSlagScenario(
            name="reported_recycling_only",
            recycling_direct_gwp_kgco2e_per_kg_slag=0.035345,
        ),
        "reported_economic_allocation": CopperSlagScenario(
            name="reported_economic_allocation",
            copper_allocation_fraction=0.0085,
            recycling_direct_gwp_kgco2e_per_kg_slag=0.035345,
        ),
        "processing_only_0_1_kwh_per_kg": CopperSlagScenario(
            name="processing_only_0_1_kwh_per_kg",
            slag_processing_kwh_per_kg=0.1,
        ),
        "ecoinvent_treatment_service_burden": CopperSlagScenario(
            name="ecoinvent_treatment_service_burden",
            treatment_service_sign=1,
        ),
        "avoided_treatment_credit_sensitivity": CopperSlagScenario(
            name="avoided_treatment_credit_sensitivity",
            treatment_service_sign=-1,
        ),
    }

    long_rows = []
    for version, factors in factors_by_version.items():
        for scenario_name, scenario in scenarios.items():
            for case in SILVA_CASES:
                impacts = compute_multi_impact(case, factors, scenario)
                totals = impact_totals(impacts)
                for impact_key, total in totals.items():
                    long_rows.append(
                        {
                            "database_version": version,
                            "scenario": scenario_name,
                            "mix_id": case["mix_id"],
                            "replacement_volume_pct": case[
                                "replacement_volume_pct"
                            ],
                            "compressive_strength_28d_mpa": case[
                                "compressive_strength_28d_mpa"
                            ],
                            "compressive_strength_118d_mpa": case[
                                "compressive_strength_118d_mpa"
                            ],
                            "water_absorption_28d_pct": case[
                                "water_absorption_28d_pct"
                            ],
                            "permeable_voids_28d_pct": case[
                                "permeable_voids_28d_pct"
                            ],
                            "qualified_28d_strength_ge_25": qualifies(
                                case,
                                strength_age_days=28,
                                minimum_strength_mpa=25,
                            ),
                            "qualified_28d_strength_and_durability": (
                                qualifies(
                                    case,
                                    strength_age_days=28,
                                    minimum_strength_mpa=25,
                                    maximum_water_absorption_pct=10,
                                    maximum_permeable_voids_pct=20,
                                )
                            ),
                            "impact_key": impact_key,
                            "impact_total": total,
                            "largest_hotspot": max(
                                impacts[impact_key],
                                key=impacts[impact_key].get,
                            ),
                            "largest_hotspot_value": max(
                                impacts[impact_key].values()
                            ),
                        }
                    )
    output_csv = (
        ROOT / "results/copper_slag_multiimpact_screening.csv"
    )
    with output_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(long_rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(long_rows)

    primary_scenario = scenarios["reported_economic_allocation"]
    crossover_rows = []
    for version, factors in factors_by_version.items():
        reference = SILVA_CASES[0]
        for case in SILVA_CASES[1:]:
            for impact_key in IMPACT_LABELS:
                crossover_rows.append(
                    {
                        "database_version": version,
                        "mix_id": case["mix_id"],
                        "replacement_volume_pct": case[
                            "replacement_volume_pct"
                        ],
                        "impact_key": impact_key,
                        "break_even_copper_allocation_fraction": (
                            break_even_copper_allocation_fraction(
                                case,
                                reference,
                                factors,
                                replace(
                                    primary_scenario,
                                    copper_allocation_fraction=0,
                                ),
                                impact_key=impact_key,
                            )
                        ),
                        "reported_allocation_fraction": 0.0085,
                        "break_even_processing_kwh_per_kg": (
                            break_even_processing_kwh_per_kg(
                                case,
                                reference,
                                factors,
                                primary_scenario,
                                impact_key=impact_key,
                            )
                        ),
                        "break_even_slag_transport_km": (
                            break_even_slag_transport_km(
                                case,
                                reference,
                                factors,
                                primary_scenario,
                                impact_key=impact_key,
                            )
                        ),
                    }
                )
    crossover_csv = (
        ROOT / "results/copper_slag_crossover_thresholds.csv"
    )
    with crossover_csv.open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(crossover_rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(crossover_rows)

    scan_rows = []
    factors_310 = factors_by_version["ecoinvent_3_10"]
    reference = SILVA_CASES[0]
    feasible_10 = SILVA_CASES[1]
    for processing in np.linspace(0, 1.2, 121):
        scenario = replace(
            primary_scenario,
            slag_processing_kwh_per_kg=float(processing),
        )
        mix_total = impact_totals(
            compute_multi_impact(feasible_10, factors_310, scenario)
        )["gwp100"]
        ref_total = impact_totals(
            compute_multi_impact(reference, factors_310, scenario)
        )["gwp100"]
        scan_rows.append(
            {
                "parameter": "slag_processing_kwh_per_kg",
                "parameter_value": float(processing),
                "mix_id": feasible_10["mix_id"],
                "gwp_delta_kgco2e_m3": mix_total - ref_total,
            }
        )
    for allocation in np.linspace(0, 0.25, 501):
        scenario = replace(
            primary_scenario,
            copper_allocation_fraction=float(allocation),
        )
        mix_total = impact_totals(
            compute_multi_impact(feasible_10, factors_310, scenario)
        )
        ref_total = impact_totals(
            compute_multi_impact(reference, factors_310, scenario)
        )
        for impact_key in IMPACT_LABELS:
            scan_rows.append(
                {
                    "parameter": (
                        f"copper_allocation_fraction__{impact_key}"
                    ),
                    "parameter_value": float(allocation),
                    "mix_id": feasible_10["mix_id"],
                    "gwp_delta_kgco2e_m3": (
                        mix_total[impact_key] - ref_total[impact_key]
                    ),
                }
            )
    scan_csv = ROOT / "results/copper_slag_crossover_scan.csv"
    with scan_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(scan_rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(scan_rows)

    performance_rules = {
        "unconstrained": {},
        "28d_strength_ge_25": {
            "strength_age_days": 28,
            "minimum_strength_mpa": 25,
        },
        "28d_strength_ge_25_absorption_le_10_voids_le_20": {
            "strength_age_days": 28,
            "minimum_strength_mpa": 25,
            "maximum_water_absorption_pct": 10,
            "maximum_permeable_voids_pct": 20,
        },
        "118d_strength_ge_25": {
            "strength_age_days": 118,
            "minimum_strength_mpa": 25,
        },
        "118d_strength_ge_25_absorption_le_10_voids_le_20": {
            "strength_age_days": 118,
            "minimum_strength_mpa": 25,
            "maximum_water_absorption_pct": 10,
            "maximum_permeable_voids_pct": 20,
        },
    }
    decisions = {}
    for rule_name, rule in performance_rules.items():
        best_any = choose_lowest_gwp(
            SILVA_CASES,
            factors_310,
            primary_scenario,
            rule,
        )
        best_waste = choose_lowest_gwp(
            SILVA_CASES,
            factors_310,
            primary_scenario,
            rule,
            waste_only=True,
        )
        decisions[rule_name] = {
            "best_any_mix": None if best_any is None else best_any["mix_id"],
            "best_waste_mix": (
                None if best_waste is None else best_waste["mix_id"]
            ),
        }

    changes_310 = relative_changes(
        SILVA_CASES, factors_310, primary_scenario
    )
    no_burden_shifting_waste = [
        case["mix_id"]
        for case in SILVA_CASES[1:]
        if qualifies(
            case,
            strength_age_days=28,
            minimum_strength_mpa=25,
            maximum_water_absorption_pct=10,
            maximum_permeable_voids_pct=20,
        )
        and all(
            changes_310[case["mix_id"]][impact_key] <= 0
            for impact_key in IMPACT_LABELS
        )
    ]

    de_pedro_20_7 = [
        {
            "mix_id": f"DEPEDRO_FC20_7_CS{case['replacement_percent']}",
            **case,
        }
        for case in DE_PEDRO_CASES
        if case["design_strength_mpa"] == 20.7
    ]
    de_pedro_changes = relative_changes(
        de_pedro_20_7, factors_310, primary_scenario
    )
    de_pedro_15_id = "DEPEDRO_FC20_7_CS15"
    reproduced_reduction = -de_pedro_changes[de_pedro_15_id][
        "gwp100"
    ]
    source_reported_reduction = 12.41

    version_direction = {}
    for version, factors in factors_by_version.items():
        changes = relative_changes(
            SILVA_CASES, factors, primary_scenario
        )
        version_direction[version] = {
            mix_id: {
                impact_key: (
                    "decrease" if value < 0 else "increase"
                )
                for impact_key, value in mix_changes.items()
            }
            for mix_id, mix_changes in changes.items()
            if mix_id != "SILVA2023_REF"
        }

    summary = {
        "scope": (
            "Cradle-to-gate foreground screening per 1 m3 concrete. "
            "The Silva experiment supplies performance data but not "
            "transport or industrial milling energy; De Pedro transport and "
            "allocation assumptions are transferred as named scenarios. "
            "Non-GWP direct recycling emissions are excluded because their "
            "environmental compartments are not reported."
        ),
        "source_reproduction": {
            "case": "De Pedro 20.7 MPa, 15% mass replacement",
            "source_reported_gwp_reduction_pct": (
                source_reported_reduction
            ),
            "reconstructed_gwp_reduction_pct": reproduced_reduction,
            "absolute_difference_percentage_points": abs(
                reproduced_reduction - source_reported_reduction
            ),
        },
        "performance_constrained_decisions_ecoinvent_3_10": decisions,
        "relative_change_pct_reported_economic_allocation_ecoinvent_3_10": (
            changes_310
        ),
        "waste_mixes_meeting_28d_performance_and_no_burden_shifting": (
            no_burden_shifting_waste
        ),
        "allocation_crossover_10pct_mix_ecoinvent_3_10": {
            row["impact_key"]: row[
                "break_even_copper_allocation_fraction"
            ]
            for row in crossover_rows
            if row["database_version"] == "ecoinvent_3_10"
            and row["mix_id"] == "SILVA2023_CS10"
        },
        "reported_allocation_fraction": 0.0085,
        "database_version_qualitative_direction": version_direction,
        "limitations": [
            "Silva strength values are figure-digitized with +/-0.15 MPa uncertainty.",
            "The transferred 40 km cement and 25 km slag distances are not Silva site data.",
            "The 0.1 kWh/kg processing scenario is a sensitivity anchor, not a reported value.",
            "The ecoinvent copper-slag activity has a negative reference product and is used only in explicit treatment-service sign scenarios.",
            "Cumulative LCIA factors cannot reconstruct linked supply chains.",
        ],
    }
    summary_json = (
        ROOT / "results/copper_slag_downstream_summary.json"
    )
    summary_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    figure, axes = plt.subplots(1, 3, figsize=(13.2, 4.1))
    replacements = [
        case["replacement_volume_pct"] for case in SILVA_CASES
    ]
    strengths_28 = [
        case["compressive_strength_28d_mpa"] for case in SILVA_CASES
    ]
    strengths_118 = [
        case["compressive_strength_118d_mpa"] for case in SILVA_CASES
    ]
    axes[0].plot(
        replacements,
        strengths_28,
        marker="o",
        linewidth=2,
        label="28 d",
        color="#2F5597",
    )
    axes[0].plot(
        replacements,
        strengths_118,
        marker="s",
        linewidth=2,
        label="118 d",
        color="#C55A11",
    )
    axes[0].axhline(
        25, color="#555555", linestyle="--", linewidth=1.2
    )
    axes[0].fill_between(
        [-1, 31], 0, 25, color="#D9D9D9", alpha=0.25
    )
    axes[0].set(
        xlabel="Copper-slag replacement (vol%)",
        ylabel="Compressive strength (MPa)",
        title="a  Performance constraint",
        xlim=(-1, 31),
    )
    axes[0].legend(frameon=False)

    bar_width = 2.0
    offsets = np.linspace(-3, 3, len(IMPACT_LABELS))
    for offset, impact_key in zip(offsets, IMPACT_LABELS):
        axes[1].bar(
            np.array(replacements[1:]) + offset,
            [
                changes_310[case["mix_id"]][impact_key]
                for case in SILVA_CASES[1:]
            ],
            width=bar_width,
            label=IMPACT_LABELS[impact_key],
        )
    axes[1].axhline(0, color="#444444", linewidth=1)
    axes[1].set(
        xlabel="Copper-slag replacement (vol%)",
        ylabel="Change relative to reference (%)",
        title="b  Burden shifting under 0.85% allocation",
        xticks=replacements[1:],
    )
    axes[1].legend(
        frameon=False, fontsize=8, ncol=2, loc="upper left"
    )

    threshold_rows = [
        row
        for row in crossover_rows
        if row["database_version"] == "ecoinvent_3_10"
        and row["mix_id"] == "SILVA2023_CS10"
    ]
    threshold_values = [
        row["break_even_copper_allocation_fraction"] * 100
        for row in threshold_rows
    ]
    axes[2].barh(
        [IMPACT_LABELS[row["impact_key"]] for row in threshold_rows],
        threshold_values,
        color=["#4C78A8", "#72B7B2", "#E45756", "#F2CF5B"],
    )
    axes[2].axvline(
        0.85,
        color="#111111",
        linestyle="--",
        linewidth=1.4,
        label="Reported 0.85%",
    )
    axes[2].set_xscale("log")
    axes[2].set(
        xlabel="Break-even copper allocation (%)",
        title="c  Allocation crossover (10% CS)",
    )
    axes[2].legend(frameon=False, fontsize=8)
    for axis in axes:
        axis.grid(axis="y", alpha=0.2)
    figure.tight_layout()
    figure_path = (
        ROOT
        / "results/copper_slag_performance_multiimpact_crossover.png"
    )
    figure.savefig(figure_path, dpi=260, bbox_inches="tight")
    plt.close(figure)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
