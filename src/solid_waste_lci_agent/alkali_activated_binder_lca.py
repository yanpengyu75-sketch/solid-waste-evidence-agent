from __future__ import annotations

from typing import Any, Mapping


IMPACT_KEYS = ("gwp100", "adp_fossil", "htp_inf", "adp_elements")


def normalized_flows(case: Mapping[str, Any]) -> dict[str, float]:
    masses = {
        "primary_waste": float(case["primary_waste_precursor_kg"]),
        "secondary_precursor": float(
            case["secondary_precursor_kg"]
        ),
        "other_precursor": float(case.get("other_precursor_kg") or 0),
        "sodium_silicate": float(case["sodium_silicate_kg"]),
        "sodium_hydroxide": float(case["sodium_hydroxide_kg"]),
        "water": float(case["water_kg"]),
    }
    total = sum(masses.values())
    if total <= 0:
        raise ValueError("Binder batch mass must be positive")
    return {key: value / total for key, value in masses.items()}


def compute_impacts(
    case: Mapping[str, Any],
    factors: Mapping[str, Mapping[str, float]],
    *,
    processing_kwh_per_kg_primary_waste: float = 0.0,
    curing_kwh_per_kg_product: float = 0.0,
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    flows = normalized_flows(case)
    totals: dict[str, float] = {}
    contributions: dict[str, dict[str, float]] = {}
    for impact_key in IMPACT_KEYS:
        impact_factors = factors[impact_key]
        row = {
            "sodium_silicate": (
                flows["sodium_silicate"]
                * impact_factors[
                    "sodium_silicate_kgco2e_per_kg"
                ]
            ),
            "sodium_hydroxide": (
                flows["sodium_hydroxide"]
                * impact_factors[
                    "sodium_hydroxide_kgco2e_per_kg"
                ]
            ),
            "water": (
                flows["water"]
                * impact_factors["water_kgco2e_per_kg"]
            ),
            "primary_waste_processing": (
                flows["primary_waste"]
                * processing_kwh_per_kg_primary_waste
                * impact_factors["electricity_kgco2e_per_kwh"]
            ),
            "curing_energy": (
                curing_kwh_per_kg_product
                * impact_factors["electricity_kgco2e_per_kwh"]
            ),
        }
        contributions[impact_key] = row
        totals[impact_key] = sum(row.values())
    return totals, contributions


def strength_normalized_impact(
    total: float,
    strength_mpa: float,
) -> float:
    if strength_mpa <= 0:
        raise ValueError("Compressive strength must be positive")
    return total / strength_mpa


def processing_energy_crossover(
    candidate: Mapping[str, Any],
    reference: Mapping[str, Any],
    factors: Mapping[str, Mapping[str, float]],
    *,
    impact_key: str = "gwp100",
) -> float | None:
    candidate_totals, _ = compute_impacts(candidate, factors)
    reference_totals, _ = compute_impacts(reference, factors)
    candidate_strength = float(
        candidate["compressive_strength_28d_mpa"]
    )
    reference_strength = float(
        reference["compressive_strength_28d_mpa"]
    )
    allowed_total = (
        reference_totals[impact_key]
        / reference_strength
        * candidate_strength
    )
    margin = allowed_total - candidate_totals[impact_key]
    waste_fraction = normalized_flows(candidate)["primary_waste"]
    electricity = factors[impact_key][
        "electricity_kgco2e_per_kwh"
    ]
    coefficient = waste_fraction * electricity
    if margin <= 0 or coefficient <= 0:
        return None
    return margin / coefficient
