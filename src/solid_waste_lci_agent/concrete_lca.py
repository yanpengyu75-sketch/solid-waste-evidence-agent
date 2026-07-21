from __future__ import annotations

from typing import Any, Dict


def compute_partial_gwp(case: Dict[str, Any], factors: Dict[str, Any]) -> Dict[str, float]:
    """Recompute the transparent partial GWP used for the public-case MVP.

    This deliberately mirrors only the reported raw-material, transport and
    elevated-curing factors. It is not a claim to reproduce the paper's full
    LCA model.
    """
    raw = factors["raw_material_kgco2e_per_kg"]
    transport = factors["transport_kgco2e_per_tkm"]
    distance = factors["transport_distance_km"]
    impacts = {
        "coarse_aggregate": case["coarse_aggregate_kg_m3"] * raw["coarse_aggregate"],
        "fine_aggregate": case["fine_aggregate_kg_m3"] * raw["fine_aggregate"],
        "fly_ash": case["fly_ash_kg_m3"] * raw["fly_ash"],
        "water": case["water_kg_m3"] * raw["water"],
        "NaOH": case["NaOH_kg_m3"] * raw["sodium_hydroxide"],
        "sodium_silicate": case["sodium_silicate_kg_m3"] * raw["sodium_silicate"],
        "transport_aggregates": (
            (case["coarse_aggregate_kg_m3"] + case["fine_aggregate_kg_m3"])
            / 1000
            * distance["aggregates"]
            * transport["aggregates"]
        ),
        "transport_fly_ash": (
            case["fly_ash_kg_m3"] / 1000 * distance["fly_ash"] * transport["fly_ash"]
        ),
        "transport_NaOH": (
            case["NaOH_kg_m3"] / 1000
            * distance["sodium_hydroxide"]
            * transport["sodium_hydroxide"]
        ),
        "transport_sodium_silicate": (
            case["sodium_silicate_kg_m3"] / 1000
            * distance["sodium_silicate"]
            * transport["sodium_silicate"]
        ),
        "elevated_curing": factors["elevated_curing_kgco2e_per_m3"],
    }
    return impacts


def rank_cases_by_grade(cases: list[Dict[str, Any]], factors: Dict[str, Any]) -> list[Dict[str, Any]]:
    ranked = []
    for case in cases:
        impacts = compute_partial_gwp(case, factors)
        ranked.append(
            {
                **case,
                "partial_gwp_kgco2e_m3": sum(impacts.values()),
                "impact_breakdown": impacts,
            }
        )
    for grade in sorted({x["strength_grade"] for x in ranked}):
        group = sorted(
            [x for x in ranked if x["strength_grade"] == grade],
            key=lambda x: x["partial_gwp_kgco2e_m3"],
        )
        for i, row in enumerate(group, start=1):
            row["rank_within_grade"] = i
    return ranked
