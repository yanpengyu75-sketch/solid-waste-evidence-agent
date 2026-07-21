from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from solid_waste_lci_agent.factor_store import (
    load_multi_impact_factor_dict,
)
from solid_waste_lci_agent.graphite_membrane_lca import (
    IMPACT_KEYS,
    GraphiteMembraneScenario,
    break_even_waste_processing_kwh_per_kg,
    impact_contributions_per_m2,
    impacts_per_m2,
    impacts_per_m3_treated,
    lifetime_throughput_m3_per_m2,
    manufacturing_flows,
    pump_electricity_kwh_per_m3,
    qualifies,
    required_lifetime_ratio_to_match,
)


ROOT = Path(__file__).resolve().parents[1]
CASE_PATH = (
    ROOT
    / "data/raw/public_cases/graphite_tailings_membrane_2026/gold.json"
)
PASSPORT_PATH = (
    ROOT / "data/processed/graphite_membrane_passport.json"
)
RESULTS = ROOT / "results"

IMPACT_LABELS = {
    "gwp100": "GWP100",
    "adp_fossil": "ADP fossil",
    "htp_inf": "HTP",
    "adp_elements": "ADP elements",
}
M2_UNITS = {
    "gwp100": "kg CO2e/m2 membrane",
    "adp_fossil": "MJ/m2 membrane",
    "htp_inf": "kg 1,4-DCB eq/m2 membrane",
    "adp_elements": "kg Sb eq/m2 membrane",
}
M3_UNITS = {
    "gwp100": "kg CO2e/m3 treated water",
    "adp_fossil": "MJ/m3 treated water",
    "htp_inf": "kg 1,4-DCB eq/m3 treated water",
    "adp_elements": "kg Sb eq/m3 treated water",
}


def load_factors(version: str) -> dict[str, dict[str, float]]:
    path = (
        ROOT
        / "data/factors"
        / f"{version}_cutoff_graphite_membrane_cml_factor_registry.csv"
    )
    return load_multi_impact_factor_dict(
        path, allowed_statuses=("published", "scenario_only")
    )


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"No rows prepared for {path}")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)


def rank_cases(
    cases: list[dict[str, object]],
    values: dict[str, dict[str, float]],
    impact_key: str,
) -> dict[str, int]:
    ordered = sorted(
        cases,
        key=lambda case: values[str(case["mix_id"])][impact_key],
    )
    return {
        str(case["mix_id"]): rank
        for rank, case in enumerate(ordered, start=1)
    }


def downstream_contributions(
    case: dict[str, object],
    factors: dict[str, dict[str, float]],
    scenario: GraphiteMembraneScenario,
) -> dict[str, dict[str, float]]:
    manufacturing = impact_contributions_per_m2(
        case, factors, scenario
    )
    throughput = lifetime_throughput_m3_per_m2(case, scenario)
    pump_kwh = pump_electricity_kwh_per_m3(scenario)
    result: dict[str, dict[str, float]] = {}
    for impact_key in IMPACT_KEYS:
        result[impact_key] = {
            f"manufacturing::{flow_key}": value / throughput
            for flow_key, value in manufacturing[impact_key].items()
        }
        result[impact_key]["operation::ideal_hydraulic_pumping"] = (
            pump_kwh
            * factors[impact_key]["electricity_cn_medium_voltage"]
        )
    return result


def build_base_screen(
    cases: list[dict[str, object]],
    factors_by_version: dict[str, dict[str, dict[str, float]]],
    scenario: GraphiteMembraneScenario,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for version, factors in factors_by_version.items():
        m2_values = {
            str(case["mix_id"]): impacts_per_m2(
                case, factors, scenario
            )
            for case in cases
        }
        m3_values = {
            str(case["mix_id"]): impacts_per_m3_treated(
                case, factors, scenario
            )
            for case in cases
        }
        rank_maps = {
            ("m2", impact_key): rank_cases(
                cases, m2_values, impact_key
            )
            for impact_key in IMPACT_KEYS
        }
        rank_maps.update(
            {
                ("m3", impact_key): rank_cases(
                    cases, m3_values, impact_key
                )
                for impact_key in IMPACT_KEYS
            }
        )
        for case in cases:
            mix_id = str(case["mix_id"])
            per_m2_contributions = impact_contributions_per_m2(
                case, factors, scenario
            )
            per_m3_contributions = downstream_contributions(
                case, factors, scenario
            )
            for functional_unit, values, contributions, units in [
                (
                    "1_m2_membrane",
                    m2_values[mix_id],
                    per_m2_contributions,
                    M2_UNITS,
                ),
                (
                    "1_m3_treated_water",
                    m3_values[mix_id],
                    per_m3_contributions,
                    M3_UNITS,
                ),
            ]:
                unit_key = "m2" if functional_unit.startswith("1_m2") else "m3"
                for impact_key in IMPACT_KEYS:
                    hotspot = max(
                        contributions[impact_key],
                        key=contributions[impact_key].get,
                    )
                    rows.append(
                        {
                            "database_version": version,
                            "scenario": scenario.name,
                            "functional_unit": functional_unit,
                            "mix_id": mix_id,
                            "sample_code": case["sample_code"],
                            "total_waste_wt_pct": case[
                                "total_waste_wt_pct"
                            ],
                            "steady_flux_l_m2_h": case[
                                "steady_flux_l_m2_h"
                            ],
                            "oil_rejection_lower_bound_pct": case[
                                "oil_rejection_lower_bound_pct"
                            ],
                            "chemical_frr_table_derived_pct": case[
                                "chemical_frr_pct"
                            ],
                            "qualified_rejection_ge_98": qualifies(
                                case
                            ),
                            "qualified_table_frr_ge_90": qualifies(
                                case,
                                minimum_chemical_frr_pct=90,
                            ),
                            "qualified_narrative_frr_ge_90": (
                                float(
                                    case[
                                        "chemical_frr_narrative_lower_bound_pct"
                                    ]
                                )
                                >= 90
                            ),
                            "impact_key": impact_key,
                            "impact_total": values[impact_key],
                            "impact_unit": units[impact_key],
                            "rank_lowest_is_1": rank_maps[
                                (unit_key, impact_key)
                            ][mix_id],
                            "largest_hotspot": hotspot,
                            "largest_hotspot_value": contributions[
                                impact_key
                            ][hotspot],
                            "largest_hotspot_share_pct": (
                                contributions[impact_key][hotspot]
                                / values[impact_key]
                                * 100
                            ),
                        }
                    )
    return rows


def build_lifetime_crossover(
    cases: list[dict[str, object]],
    factors_by_version: dict[str, dict[str, dict[str, float]]],
    scenario: GraphiteMembraneScenario,
) -> list[dict[str, object]]:
    reference = cases[0]
    rows: list[dict[str, object]] = []
    for version, factors in factors_by_version.items():
        for candidate in cases[1:]:
            candidate_impacts = impacts_per_m2(
                candidate, factors, scenario
            )
            reference_impacts = impacts_per_m2(
                reference, factors, scenario
            )
            for impact_key in IMPACT_KEYS:
                ratio = required_lifetime_ratio_to_match(
                    candidate,
                    reference,
                    factors,
                    scenario,
                    impact_key=impact_key,
                )
                rows.append(
                    {
                        "database_version": version,
                        "reference_mix_id": reference["mix_id"],
                        "candidate_mix_id": candidate["mix_id"],
                        "candidate_total_waste_wt_pct": candidate[
                            "total_waste_wt_pct"
                        ],
                        "impact_key": impact_key,
                        "required_candidate_lifetime_ratio": ratio,
                        "reference_lifetime_h": (
                            scenario.lifetime_hours
                        ),
                        "required_candidate_lifetime_h": (
                            ratio * scenario.lifetime_hours
                        ),
                        "reference_steady_flux_l_m2_h": reference[
                            "steady_flux_l_m2_h"
                        ],
                        "candidate_steady_flux_l_m2_h": candidate[
                            "steady_flux_l_m2_h"
                        ],
                        "reference_impact_per_m2": reference_impacts[
                            impact_key
                        ],
                        "candidate_impact_per_m2": candidate_impacts[
                            impact_key
                        ],
                    }
                )
    return rows


def build_processing_crossover(
    cases: list[dict[str, object]],
    factors_by_version: dict[str, dict[str, dict[str, float]]],
) -> list[dict[str, object]]:
    reference = cases[0]
    rows: list[dict[str, object]] = []
    for version, factors in factors_by_version.items():
        for candidate in cases[1:]:
            for impact_key in IMPACT_KEYS:
                threshold = break_even_waste_processing_kwh_per_kg(
                    candidate,
                    reference,
                    factors,
                    impact_key=impact_key,
                )
                rows.append(
                    {
                        "database_version": version,
                        "reference_mix_id": reference["mix_id"],
                        "candidate_mix_id": candidate["mix_id"],
                        "candidate_total_waste_wt_pct": candidate[
                            "total_waste_wt_pct"
                        ],
                        "impact_key": impact_key,
                        "break_even_waste_processing_kwh_per_kg_waste": (
                            threshold
                        ),
                    }
                )
    return rows


def build_sensitivity_scan(
    cases: list[dict[str, object]],
    factors_by_version: dict[str, dict[str, dict[str, float]]],
) -> tuple[list[dict[str, object]], dict[str, object]]:
    rows: list[dict[str, object]] = []
    best_counts = {
        functional_unit: {
            impact_key: Counter()
            for impact_key in IMPACT_KEYS
        }
        for functional_unit in ("m2", "m3")
    }
    scenario_count = 0
    for (
        version,
        support_mass,
        firing_energy,
        waste_processing,
        lifetime,
    ) in product(
        factors_by_version,
        (4.0, 4.5, 5.0),
        (0.55, 0.69, 0.83),
        (0.0, 0.1, 0.2),
        (500.0, 1000.0, 5000.0),
    ):
        factors = factors_by_version[version]
        scenario = GraphiteMembraneScenario(
            name="factorial_sensitivity",
            support_areal_mass_kg_m2=support_mass,
            firing_energy_kwh_per_kg_support=firing_energy,
            waste_processing_kwh_per_kg_waste=waste_processing,
            lifetime_hours=lifetime,
        )
        m2_values = {
            str(case["mix_id"]): impacts_per_m2(
                case, factors, scenario
            )
            for case in cases
        }
        m3_values = {
            str(case["mix_id"]): impacts_per_m3_treated(
                case, factors, scenario
            )
            for case in cases
        }
        ranks = {
            ("m2", impact_key): rank_cases(
                cases, m2_values, impact_key
            )
            for impact_key in IMPACT_KEYS
        }
        ranks.update(
            {
                ("m3", impact_key): rank_cases(
                    cases, m3_values, impact_key
                )
                for impact_key in IMPACT_KEYS
            }
        )
        for functional_unit, values in [
            ("m2", m2_values),
            ("m3", m3_values),
        ]:
            for impact_key in IMPACT_KEYS:
                best_mix = min(
                    cases,
                    key=lambda case: values[str(case["mix_id"])][
                        impact_key
                    ],
                )
                best_counts[functional_unit][impact_key][
                    str(best_mix["mix_id"])
                ] += 1
        for case in cases:
            mix_id = str(case["mix_id"])
            row: dict[str, object] = {
                "database_version": version,
                "support_areal_mass_kg_m2": support_mass,
                "firing_energy_kwh_per_kg_support": firing_energy,
                "waste_processing_kwh_per_kg_waste": (
                    waste_processing
                ),
                "lifetime_hours": lifetime,
                "mix_id": mix_id,
                "total_waste_wt_pct": case[
                    "total_waste_wt_pct"
                ],
                "steady_flux_l_m2_h": case[
                    "steady_flux_l_m2_h"
                ],
            }
            for impact_key in IMPACT_KEYS:
                row[f"m2_{impact_key}"] = m2_values[mix_id][
                    impact_key
                ]
                row[f"m2_rank_{impact_key}"] = ranks[
                    ("m2", impact_key)
                ][mix_id]
                row[f"m3_{impact_key}"] = m3_values[mix_id][
                    impact_key
                ]
                row[f"m3_rank_{impact_key}"] = ranks[
                    ("m3", impact_key)
                ][mix_id]
            rows.append(row)
        scenario_count += 1
    summary = {
        "factorial_scenarios": scenario_count,
        "case_evaluations": len(rows),
        "best_mix_frequency": {
            functional_unit: {
                impact_key: dict(counter)
                for impact_key, counter in impact_counters.items()
            }
            for functional_unit, impact_counters in best_counts.items()
        },
    }
    return rows, summary


def build_summary(
    cases: list[dict[str, object]],
    passport: dict[str, object],
    factors_by_version: dict[str, dict[str, dict[str, float]]],
    base_scenario: GraphiteMembraneScenario,
    lifetime_rows: list[dict[str, object]],
    processing_rows: list[dict[str, object]],
    sensitivity_summary: dict[str, object],
) -> dict[str, object]:
    factors = factors_by_version["ecoinvent_3_10"]
    reference = cases[0]
    high_waste = cases[-1]
    m2 = {
        str(case["mix_id"]): impacts_per_m2(
            case, factors, base_scenario
        )
        for case in cases
    }
    m3 = {
        str(case["mix_id"]): impacts_per_m3_treated(
            case, factors, base_scenario
        )
        for case in cases
    }
    best_m2 = {
        impact_key: min(
            cases,
            key=lambda case: m2[str(case["mix_id"])][impact_key],
        )["mix_id"]
        for impact_key in IMPACT_KEYS
    }
    best_m3 = {
        impact_key: min(
            cases,
            key=lambda case: m3[str(case["mix_id"])][impact_key],
        )["mix_id"]
        for impact_key in IMPACT_KEYS
    }
    reference_id = str(reference["mix_id"])
    high_waste_id = str(high_waste["mix_id"])
    relative_change = {
        "per_m2_high_waste_vs_reference_pct": {
            impact_key: (
                m2[high_waste_id][impact_key]
                / m2[reference_id][impact_key]
                - 1
            )
            * 100
            for impact_key in IMPACT_KEYS
        },
        "per_m3_high_waste_vs_reference_pct": {
            impact_key: (
                m3[high_waste_id][impact_key]
                / m3[reference_id][impact_key]
                - 1
            )
            * 100
            for impact_key in IMPACT_KEYS
        },
    }
    manufacturing = impact_contributions_per_m2(
        reference, factors, base_scenario
    )
    downstream = downstream_contributions(
        reference, factors, base_scenario
    )
    hotspot_summary = {}
    for impact_key in IMPACT_KEYS:
        m2_hotspot = max(
            manufacturing[impact_key],
            key=manufacturing[impact_key].get,
        )
        m3_hotspot = max(
            downstream[impact_key],
            key=downstream[impact_key].get,
        )
        hotspot_summary[impact_key] = {
            "per_m2_largest_hotspot": m2_hotspot,
            "per_m2_largest_hotspot_share_pct": (
                manufacturing[impact_key][m2_hotspot]
                / m2[reference_id][impact_key]
                * 100
            ),
            "per_m3_largest_hotspot": m3_hotspot,
            "per_m3_largest_hotspot_share_pct": (
                downstream[impact_key][m3_hotspot]
                / m3[reference_id][impact_key]
                * 100
            ),
        }
    lifetime_310 = {
        row["candidate_mix_id"]: {}
        for row in lifetime_rows
        if row["database_version"] == "ecoinvent_3_10"
    }
    for row in lifetime_rows:
        if row["database_version"] != "ecoinvent_3_10":
            continue
        lifetime_310[str(row["candidate_mix_id"])][
            str(row["impact_key"])
        ] = row["required_candidate_lifetime_ratio"]
    processing_310 = {
        row["candidate_mix_id"]: {}
        for row in processing_rows
        if row["database_version"] == "ecoinvent_3_10"
    }
    for row in processing_rows:
        if row["database_version"] != "ecoinvent_3_10":
            continue
        processing_310[str(row["candidate_mix_id"])][
            str(row["impact_key"])
        ] = row[
            "break_even_waste_processing_kwh_per_kg_waste"
        ]
    return {
        "source": {
            "citation": (
                "Li et al. 2026, Chemical Engineering Journal 527, "
                "171733"
            ),
            "doi": "10.1016/j.cej.2025.171733",
            "case_count": len(cases),
        },
        "scope": (
            "Screening comparison of four 1300 C ceramic-membrane "
            "formulations. Manufacturing includes bauxite, alumina "
            "separation-layer powder, maize starch and firing "
            "electricity. Graphite tailings and fly ash receive zero "
            "upstream burden under cut-off, with preprocessing "
            "electricity varied separately. The downstream functional "
            "unit amortizes manufacturing over steady flux and an "
            "assumed lifetime, then adds ideal hydraulic pumping at "
            "1 bar."
        ),
        "base_scenario": {
            "support_areal_mass_kg_m2": (
                base_scenario.support_areal_mass_kg_m2
            ),
            "firing_energy_kwh_per_kg_support": (
                base_scenario.firing_energy_kwh_per_kg_support
            ),
            "waste_processing_kwh_per_kg_waste": (
                base_scenario.waste_processing_kwh_per_kg_waste
            ),
            "lifetime_hours": base_scenario.lifetime_hours,
            "pressure_bar": base_scenario.pressure_bar,
            "pump_efficiency": base_scenario.pump_efficiency,
            "ideal_pump_electricity_kwh_per_m3": (
                pump_electricity_kwh_per_m3(base_scenario)
            ),
        },
        "source_conflicts_retained": passport["unresolved_fields"][:3],
        "qualification": {
            "rejection_ge_98_mix_ids": [
                case["mix_id"] for case in cases if qualifies(case)
            ],
            "table_derived_frr_ge_90_mix_ids": [
                case["mix_id"]
                for case in cases
                if qualifies(
                    case, minimum_chemical_frr_pct=90
                )
            ],
            "narrative_claim_frr_ge_90_mix_ids": [
                case["mix_id"]
                for case in cases
                if float(
                    case[
                        "chemical_frr_narrative_lower_bound_pct"
                    ]
                )
                >= 90
            ],
        },
        "base_decisions_ecoinvent_3_10": {
            "lowest_impact_per_m2": best_m2,
            "lowest_impact_per_m3": best_m3,
            "functional_unit_ranking_reversal": {
                impact_key: best_m2[impact_key]
                != best_m3[impact_key]
                for impact_key in IMPACT_KEYS
            },
            "relative_change": relative_change,
        },
        "reference_hotspots_ecoinvent_3_10": hotspot_summary,
        "required_lifetime_ratio_vs_R3_63_ecoinvent_3_10": (
            lifetime_310
        ),
        "waste_processing_crossover_kwh_per_kg_ecoinvent_3_10": (
            processing_310
        ),
        "sensitivity": sensitivity_summary,
        "foreground_flows_base_scenario": {
            str(case["mix_id"]): manufacturing_flows(
                case, base_scenario
            )
            for case in cases
        },
        "limitations": [
            (
                "The assumed service lifetime is not reported by the "
                "source and is used only to expose the lifetime "
                "crossover."
            ),
            (
                "The source reports only one fouling-cleaning cycle; "
                "long-term flux decline and replacement frequency are "
                "unknown."
            ),
            (
                "Cleaning chemicals, ethanol, PVA, forming, polishing, "
                "module assembly and end of life are excluded because "
                "quantities are not reported."
            ),
            (
                "The pumping term is an ideal hydraulic minimum based "
                "on pressure and pump efficiency, not measured plant "
                "electricity."
            ),
            (
                "The ecoinvent workbooks provide cumulative LCIA "
                "factors and cannot reconstruct linked supply chains."
            ),
        ],
    }


def build_figure(
    cases: list[dict[str, object]],
    factors: dict[str, dict[str, float]],
    scenario: GraphiteMembraneScenario,
    lifetime_rows: list[dict[str, object]],
) -> None:
    labels = [str(case["sample_code"]).replace("GTCM-", "") for case in cases]
    reference_id = str(cases[0]["mix_id"])
    zero_processing = {
        str(case["mix_id"]): impacts_per_m2(
            case, factors, scenario
        )["gwp100"]
        for case in cases
    }
    processing_scenario = replace(
        scenario, waste_processing_kwh_per_kg_waste=0.1
    )
    processing = {
        str(case["mix_id"]): impacts_per_m2(
            case, factors, processing_scenario
        )["gwp100"]
        for case in cases
    }
    downstream = {
        str(case["mix_id"]): impacts_per_m3_treated(
            case, factors, scenario
        )["gwp100"]
        for case in cases
    }
    zero_norm = np.array(
        [
            zero_processing[str(case["mix_id"])]
            / zero_processing[reference_id]
            * 100
            for case in cases
        ]
    )
    processing_norm = np.array(
        [
            processing[str(case["mix_id"])]
            / processing[reference_id]
            * 100
            for case in cases
        ]
    )
    downstream_norm = np.array(
        [
            downstream[str(case["mix_id"])]
            / downstream[reference_id]
            * 100
            for case in cases
        ]
    )

    figure, axes = plt.subplots(1, 3, figsize=(13.2, 4.2))
    x = np.arange(len(cases))
    width = 0.35
    axes[0].bar(
        x - width / 2,
        zero_norm,
        width,
        color="#4C78A8",
        label="0 kWh kg$^{-1}$ waste",
    )
    axes[0].bar(
        x + width / 2,
        processing_norm,
        width,
        color="#F58518",
        label="0.1 kWh kg$^{-1}$ waste",
    )
    axes[0].axhline(100, color="#444444", linewidth=1)
    axes[0].set(
        xticks=x,
        xticklabels=labels,
        ylabel="GWP relative to R3.63 (%)",
        title="a  Manufacturing functional unit",
    )
    axes[0].legend(frameon=False, fontsize=8)

    axes[1].bar(
        x,
        downstream_norm,
        color=["#2F5597", "#6BAED6", "#9ECAE1", "#C6DBEF"],
    )
    axes[1].axhline(100, color="#444444", linewidth=1)
    axes[1].set(
        xticks=x,
        xticklabels=labels,
        ylabel="GWP relative to R3.63 (%)",
        title="b  1 m$^3$ treated-water functional unit",
    )

    lifetime_310 = [
        row
        for row in lifetime_rows
        if row["database_version"] == "ecoinvent_3_10"
        and row["impact_key"] == "gwp100"
    ]
    axes[2].bar(
        [
            str(row["candidate_mix_id"])
            .replace("GTCM-", "")
            .replace("-1300C", "")
            for row in lifetime_310
        ],
        [
            float(row["required_candidate_lifetime_ratio"])
            for row in lifetime_310
        ],
        color=["#72B7B2", "#54A24B", "#E45756"],
    )
    axes[2].axhline(
        1,
        color="#444444",
        linestyle="--",
        linewidth=1,
        label="Equal lifetime",
    )
    axes[2].set(
        ylabel="Required lifetime / R3.63 lifetime",
        title="c  Lifetime needed to offset lower flux",
    )
    axes[2].legend(frameon=False, fontsize=8)
    for axis in axes:
        axis.grid(axis="y", alpha=0.2)
    figure.tight_layout()
    figure.savefig(
        RESULTS / "graphite_membrane_functional_unit_crossover.png",
        dpi=280,
        bbox_inches="tight",
    )
    plt.close(figure)


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    cases = json.loads(CASE_PATH.read_text(encoding="utf-8"))
    passport = json.loads(PASSPORT_PATH.read_text(encoding="utf-8"))
    factors_by_version = {
        "ecoinvent_3_9_1": load_factors("ecoinvent_3_9_1"),
        "ecoinvent_3_10": load_factors("ecoinvent_3_10"),
    }
    base_scenario = GraphiteMembraneScenario(
        name="base_cutoff_zero_processing",
        support_areal_mass_kg_m2=4.5,
        firing_energy_kwh_per_kg_support=0.8,
        waste_processing_kwh_per_kg_waste=0.0,
        lifetime_hours=1000,
    )

    base_rows = build_base_screen(
        cases, factors_by_version, base_scenario
    )
    lifetime_rows = build_lifetime_crossover(
        cases, factors_by_version, base_scenario
    )
    processing_rows = build_processing_crossover(
        cases, factors_by_version
    )
    sensitivity_rows, sensitivity_summary = (
        build_sensitivity_scan(cases, factors_by_version)
    )
    write_csv(
        RESULTS / "graphite_membrane_multiimpact_screening.csv",
        base_rows,
    )
    write_csv(
        RESULTS / "graphite_membrane_lifetime_crossover.csv",
        lifetime_rows,
    )
    write_csv(
        RESULTS / "graphite_membrane_processing_crossover.csv",
        processing_rows,
    )
    write_csv(
        RESULTS / "graphite_membrane_sensitivity_scan.csv",
        sensitivity_rows,
    )

    summary = build_summary(
        cases,
        passport,
        factors_by_version,
        base_scenario,
        lifetime_rows,
        processing_rows,
        sensitivity_summary,
    )
    (
        RESULTS / "graphite_membrane_downstream_summary.json"
    ).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    build_figure(
        cases,
        factors_by_version["ecoinvent_3_10"],
        base_scenario,
        lifetime_rows,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
