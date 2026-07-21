from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


IMPACT_KEYS = ("gwp100", "adp_fossil", "htp_inf", "adp_elements")


@dataclass(frozen=True)
class GraphiteMembraneScenario:
    name: str
    support_areal_mass_kg_m2: float = 4.5
    firing_energy_kwh_per_kg_support: float = 0.8
    alumina_layer_kg_m2: float = 0.00005 / (
        3.141592653589793 * (0.03 / 2) ** 2
    )
    starch_fraction_of_support: float = 0.05
    waste_processing_kwh_per_kg_waste: float = 0.0
    pressure_bar: float = 1.0
    pump_efficiency: float = 0.70
    lifetime_hours: float = 1000.0


def manufacturing_flows(
    case: Mapping[str, float | str],
    scenario: GraphiteMembraneScenario,
) -> dict[str, float]:
    support = scenario.support_areal_mass_kg_m2
    graphite_tailings = support * float(case["gt_wt_pct"]) / 100
    fly_ash = support * float(case["fa_wt_pct"]) / 100
    bauxite = support * float(case["ba_wt_pct"]) / 100
    total_waste = graphite_tailings + fly_ash
    return {
        "bauxite_market": bauxite,
        "aluminium_oxide_non_metallurgical": (
            scenario.alumina_layer_kg_m2
        ),
        "maize_starch_market": (
            support * scenario.starch_fraction_of_support
        ),
        "electricity_cn_medium_voltage": (
            support * scenario.firing_energy_kwh_per_kg_support
            + total_waste
            * scenario.waste_processing_kwh_per_kg_waste
        ),
        "graphite_tailings_cutoff_kg": graphite_tailings,
        "fly_ash_cutoff_kg": fly_ash,
    }


def impacts_per_m2(
    case: Mapping[str, float | str],
    factors: Mapping[str, Mapping[str, float]],
    scenario: GraphiteMembraneScenario,
) -> dict[str, float]:
    contributions = impact_contributions_per_m2(
        case, factors, scenario
    )
    return {
        impact_key: sum(impact_contributions.values())
        for impact_key, impact_contributions in contributions.items()
    }


def impact_contributions_per_m2(
    case: Mapping[str, float | str],
    factors: Mapping[str, Mapping[str, float]],
    scenario: GraphiteMembraneScenario,
) -> dict[str, dict[str, float]]:
    flows = manufacturing_flows(case, scenario)
    contributions: dict[str, dict[str, float]] = {}
    for impact_key in IMPACT_KEYS:
        impact_factors = factors[impact_key]
        contributions[impact_key] = {
            factor_key: amount * impact_factors[factor_key]
            for factor_key, amount in flows.items()
            if factor_key in impact_factors
        }
    return contributions


def pump_electricity_kwh_per_m3(
    scenario: GraphiteMembraneScenario,
) -> float:
    pressure_pa = scenario.pressure_bar * 100_000
    return pressure_pa / scenario.pump_efficiency / 3_600_000


def lifetime_throughput_m3_per_m2(
    case: Mapping[str, float | str],
    scenario: GraphiteMembraneScenario,
) -> float:
    return (
        float(case["steady_flux_l_m2_h"])
        * scenario.lifetime_hours
        / 1000
    )


def impacts_per_m3_treated(
    case: Mapping[str, float | str],
    factors: Mapping[str, Mapping[str, float]],
    scenario: GraphiteMembraneScenario,
) -> dict[str, float]:
    manufacturing = impacts_per_m2(case, factors, scenario)
    throughput = lifetime_throughput_m3_per_m2(case, scenario)
    pump_kwh = pump_electricity_kwh_per_m3(scenario)
    return {
        impact_key: (
            manufacturing[impact_key] / throughput
            + pump_kwh
            * factors[impact_key]["electricity_cn_medium_voltage"]
        )
        for impact_key in IMPACT_KEYS
    }


def qualifies(
    case: Mapping[str, float | str],
    *,
    minimum_rejection_pct: float = 98.0,
    minimum_chemical_frr_pct: float | None = None,
) -> bool:
    lower_bound = float(case["oil_rejection_lower_bound_pct"])
    if lower_bound < minimum_rejection_pct:
        return False
    if minimum_chemical_frr_pct is None:
        return True
    chemical_frr = float(case["chemical_frr_pct"])
    return chemical_frr >= minimum_chemical_frr_pct


def required_lifetime_ratio_to_match(
    candidate: Mapping[str, float | str],
    reference: Mapping[str, float | str],
    factors: Mapping[str, Mapping[str, float]],
    scenario: GraphiteMembraneScenario,
    *,
    impact_key: str,
) -> float:
    """Candidate lifetime/reference lifetime needed for equal embodied impact.

    Pumping energy is common per treated volume at the same pressure and pump
    efficiency, so it cancels in this manufacturing-lifetime crossover.
    """

    candidate_m2 = impacts_per_m2(candidate, factors, scenario)[impact_key]
    reference_m2 = impacts_per_m2(reference, factors, scenario)[impact_key]
    candidate_flux = float(candidate["steady_flux_l_m2_h"])
    reference_flux = float(reference["steady_flux_l_m2_h"])
    return (
        candidate_m2
        / candidate_flux
        * reference_flux
        / reference_m2
    )


def break_even_waste_processing_kwh_per_kg(
    candidate: Mapping[str, float | str],
    reference: Mapping[str, float | str],
    factors: Mapping[str, Mapping[str, float]],
    *,
    impact_key: str,
) -> float | None:
    """Processing electricity where two membranes have equal impact per m2.

    The comparison assumes the same support areal mass, firing energy,
    starch fraction and alumina coating. Only bauxite substitution and
    waste-preprocessing electricity differ between formulations.
    """

    candidate_waste_fraction = (
        float(candidate["gt_wt_pct"])
        + float(candidate["fa_wt_pct"])
    ) / 100
    reference_waste_fraction = (
        float(reference["gt_wt_pct"])
        + float(reference["fa_wt_pct"])
    ) / 100
    extra_waste_fraction = (
        candidate_waste_fraction - reference_waste_fraction
    )
    if extra_waste_fraction <= 0:
        return None

    candidate_bauxite_fraction = (
        float(candidate["ba_wt_pct"]) / 100
    )
    reference_bauxite_fraction = (
        float(reference["ba_wt_pct"]) / 100
    )
    avoided_bauxite_fraction = (
        reference_bauxite_fraction - candidate_bauxite_fraction
    )
    if avoided_bauxite_fraction <= 0:
        return None

    electricity_factor = factors[impact_key][
        "electricity_cn_medium_voltage"
    ]
    if electricity_factor <= 0:
        return None
    bauxite_factor = factors[impact_key]["bauxite_market"]
    return (
        avoided_bauxite_fraction
        * bauxite_factor
        / (extra_waste_fraction * electricity_factor)
    )
