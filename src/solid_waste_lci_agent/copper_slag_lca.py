from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any


MATERIAL_FACTOR_KEYS = {
    "cement": "portland_cement_kgco2e_per_kg",
    "coarse_aggregate": "coarse_aggregate_kgco2e_per_kg",
    "fine_aggregate": "fine_aggregate_kgco2e_per_kg",
    "water": "water_kgco2e_per_kg",
    "superplasticizer": "superplasticizer_kgco2e_per_kg",
}


@dataclass(frozen=True)
class CopperSlagScenario:
    name: str
    cement_transport_km: float = 40.0
    slag_transport_km: float = 25.0
    aggregate_transport_km: float = 0.0
    slag_processing_kwh_per_kg: float = 0.0
    mixing_electricity_kwh_per_m3: float = 0.0
    copper_allocation_fraction: float = 0.0
    copper_kg_per_kg_slag: float = 0.613
    recycling_direct_gwp_kgco2e_per_kg_slag: float = 0.0
    treatment_service_sign: int = 0

    def __post_init__(self) -> None:
        nonnegative = {
            "cement_transport_km": self.cement_transport_km,
            "slag_transport_km": self.slag_transport_km,
            "aggregate_transport_km": self.aggregate_transport_km,
            "slag_processing_kwh_per_kg": (
                self.slag_processing_kwh_per_kg
            ),
            "mixing_electricity_kwh_per_m3": (
                self.mixing_electricity_kwh_per_m3
            ),
            "copper_allocation_fraction": self.copper_allocation_fraction,
            "copper_kg_per_kg_slag": self.copper_kg_per_kg_slag,
            "recycling_direct_gwp_kgco2e_per_kg_slag": (
                self.recycling_direct_gwp_kgco2e_per_kg_slag
            ),
        }
        invalid = [key for key, value in nonnegative.items() if value < 0]
        if invalid:
            raise ValueError(
                "Scenario values must be non-negative: "
                + ", ".join(invalid)
            )
        if self.treatment_service_sign not in {-1, 0, 1}:
            raise ValueError(
                "treatment_service_sign must be -1, 0 or 1"
            )


def _mass(mix: dict[str, Any], component: str) -> float:
    return float(mix.get(f"{component}_kg_m3", 0.0) or 0.0)


def compute_multi_impact(
    mix: dict[str, Any],
    factors_by_impact: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
) -> dict[str, dict[str, float]]:
    """Compute a transparent foreground-plus-background screening result."""
    slag_mass = _mass(mix, "copper_slag")
    cement_mass = _mass(mix, "cement")
    aggregate_mass = _mass(mix, "coarse_aggregate") + _mass(
        mix, "fine_aggregate"
    )
    results: dict[str, dict[str, float]] = {}
    for impact_key, factors in factors_by_impact.items():
        breakdown: dict[str, float] = {}
        for component, factor_key in MATERIAL_FACTOR_KEYS.items():
            mass = _mass(mix, component)
            if mass == 0:
                continue
            breakdown[component] = mass * factors[factor_key]
        transport_factor = factors["transport_kgco2e_per_tkm"]
        breakdown["transport_cement"] = (
            cement_mass
            / 1000.0
            * scenario.cement_transport_km
            * transport_factor
        )
        breakdown["transport_copper_slag"] = (
            slag_mass
            / 1000.0
            * scenario.slag_transport_km
            * transport_factor
        )
        breakdown["transport_aggregates"] = (
            aggregate_mass
            / 1000.0
            * scenario.aggregate_transport_km
            * transport_factor
        )
        breakdown["copper_slag_processing"] = (
            slag_mass
            * scenario.slag_processing_kwh_per_kg
            * factors["electricity_kgco2e_per_kwh"]
        )
        breakdown["mixing_electricity"] = (
            scenario.mixing_electricity_kwh_per_m3
            * factors["electricity_kgco2e_per_kwh"]
        )
        breakdown["allocated_copper_production"] = (
            slag_mass
            * scenario.copper_allocation_fraction
            * scenario.copper_kg_per_kg_slag
            * factors["copper_cathode_kgco2e_per_kg"]
        )
        breakdown["copper_slag_treatment_service"] = (
            slag_mass
            * scenario.treatment_service_sign
            * factors["copper_slag_market_kgco2e_per_kg"]
        )
        breakdown["reported_recycling_direct_gwp"] = (
            slag_mass
            * scenario.recycling_direct_gwp_kgco2e_per_kg_slag
            if impact_key == "gwp100"
            else 0.0
        )
        results[impact_key] = breakdown
    return results


def impact_totals(
    impacts: dict[str, dict[str, float]]
) -> dict[str, float]:
    return {
        impact_key: sum(breakdown.values())
        for impact_key, breakdown in impacts.items()
    }


def qualifies(
    mix: dict[str, Any],
    *,
    strength_age_days: int | None = None,
    minimum_strength_mpa: float | None = None,
    maximum_water_absorption_pct: float | None = None,
    maximum_permeable_voids_pct: float | None = None,
) -> bool:
    if minimum_strength_mpa is not None:
        if strength_age_days is None:
            raise ValueError(
                "strength_age_days is required with a strength threshold"
            )
        strength = mix.get(
            f"compressive_strength_{strength_age_days}d_mpa"
        )
        if strength is None or float(strength) < minimum_strength_mpa:
            return False
    if maximum_water_absorption_pct is not None:
        absorption = mix.get("water_absorption_28d_pct")
        if (
            absorption is None
            or float(absorption) > maximum_water_absorption_pct
        ):
            return False
    if maximum_permeable_voids_pct is not None:
        voids = mix.get("permeable_voids_28d_pct")
        if voids is None or float(voids) > maximum_permeable_voids_pct:
            return False
    return True


def impact_delta(
    mix: dict[str, Any],
    reference: dict[str, Any],
    factors_by_impact: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
    impact_key: str,
) -> float:
    mix_total = impact_totals(
        compute_multi_impact(mix, factors_by_impact, scenario)
    )[impact_key]
    reference_total = impact_totals(
        compute_multi_impact(reference, factors_by_impact, scenario)
    )[impact_key]
    return mix_total - reference_total


def break_even_processing_kwh_per_kg(
    mix: dict[str, Any],
    reference: dict[str, Any],
    factors_by_impact: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
    *,
    impact_key: str = "gwp100",
) -> float | None:
    zero_processing = replace(
        scenario, slag_processing_kwh_per_kg=0.0
    )
    delta_zero = impact_delta(
        mix,
        reference,
        factors_by_impact,
        zero_processing,
        impact_key,
    )
    coefficient = (
        _mass(mix, "copper_slag")
        * factors_by_impact[impact_key][
            "electricity_kgco2e_per_kwh"
        ]
    )
    if delta_zero >= 0 or coefficient <= 0:
        return None
    return -delta_zero / coefficient


def break_even_slag_transport_km(
    mix: dict[str, Any],
    reference: dict[str, Any],
    factors_by_impact: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
    *,
    impact_key: str = "gwp100",
) -> float | None:
    zero_transport = replace(scenario, slag_transport_km=0.0)
    delta_zero = impact_delta(
        mix,
        reference,
        factors_by_impact,
        zero_transport,
        impact_key,
    )
    coefficient = (
        _mass(mix, "copper_slag")
        / 1000.0
        * factors_by_impact[impact_key][
            "transport_kgco2e_per_tkm"
        ]
    )
    if delta_zero >= 0 or coefficient <= 0:
        return None
    return -delta_zero / coefficient


def break_even_copper_allocation_fraction(
    mix: dict[str, Any],
    reference: dict[str, Any],
    factors_by_impact: dict[str, dict[str, float]],
    scenario: CopperSlagScenario,
    *,
    impact_key: str = "gwp100",
) -> float | None:
    zero_allocation = replace(
        scenario, copper_allocation_fraction=0.0
    )
    delta_zero = impact_delta(
        mix,
        reference,
        factors_by_impact,
        zero_allocation,
        impact_key,
    )
    coefficient = (
        _mass(mix, "copper_slag")
        * scenario.copper_kg_per_kg_slag
        * factors_by_impact[impact_key][
            "copper_cathode_kgco2e_per_kg"
        ]
    )
    if delta_zero >= 0 or coefficient <= 0:
        return None
    return -delta_zero / coefficient
