from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.passport import assert_valid_passport
from solid_waste_lci_agent.schema import (
    Evidence,
    WasteValorizationPassport,
    to_dict,
)


ROOT = Path(__file__).resolve().parents[1]
DE_PEDRO_DIR = (
    ROOT / "data/raw/public_cases/copper_slag_2023"
)
SILVA_DIR = (
    ROOT / "data/raw/public_cases/copper_slag_performance_2023"
)


def build_de_pedro() -> WasteValorizationPassport:
    cases = json.loads((DE_PEDRO_DIR / "gold.json").read_text())
    return WasteValorizationPassport(
        passport_id="WVP_DE_PEDRO_2023_COPPER_SLAG_CONCRETE",
        source_id="de_pedro2023_copper_slag_lca",
        waste_name="copper slag",
        valorization_route=(
            "partial Portland-cement substitution in concrete"
        ),
        target_product="ready-mixed concrete",
        replaced_material="Portland cement",
        replacement_basis="mass",
        functional_unit="1 m3 concrete at the specified design strength",
        foreground_cases=cases,
        material_properties={},
        process_requirements={
            "collection_and_treatment": "reported",
            "recycling_inventory_source": "Kua (2018)",
            "reported_direct_co2_kg_per_kg_slag": 0.035345,
            "cement_transport_km": 40.0,
            "copper_slag_transport_km": 25.0,
        },
        performance_observations=[
            {
                "status": "design_strength_only",
                "design_strengths_mpa": [20.7, 27.5, 34.5, 41.4],
                "measured_strength_reported": False,
            }
        ],
        system_boundary={
            "type": "cradle-to-gate",
            "natural_aggregate_transport": "assumed negligible",
            "construction_and_use": "excluded",
        },
        allocation={
            "mode": "economic",
            "fraction": 0.0085,
            "copper_kg_per_kg_slag": 0.613,
            "authority": "reported study assumption",
        },
        unresolved_fields=[
            "measured compressive strength for the 16 design mixes",
            "industrial electricity for copper-slag treatment",
            "trace-emission compartments in the recycling inventory",
        ],
        evidence=[
            Evidence(
                "de_pedro2023_copper_slag_lca",
                "Table 3",
                "Concrete mix proportions on a per cubic meter basis.",
                "table",
            ),
            Evidence(
                "de_pedro2023_copper_slag_lca",
                "Section 2.2.4",
                "The contribution of the CS was considered to correspond to 0.85%.",
                "text",
            ),
        ],
        data_status="source_grounded_design_case",
    )


def build_silva() -> WasteValorizationPassport:
    cases = json.loads((SILVA_DIR / "gold.json").read_text())
    return WasteValorizationPassport(
        passport_id="WVP_SILVA_2023_COPPER_SLAG_PERFORMANCE",
        source_id="silva2023_copper_slag_performance",
        waste_name="copper slag",
        valorization_route=(
            "partial Portland-cement substitution in concrete"
        ),
        target_product="laboratory concrete",
        replaced_material="Portland cement",
        replacement_basis="volume",
        functional_unit="1 m3 concrete satisfying stated performance limits",
        foreground_cases=cases,
        material_properties={
            "copper_slag_density_g_cm3": 3.55,
            "particle_size_range_um": [0.55, 120.0],
            "mean_particle_size_um": 24.94,
            "composition_mass_pct": {
                "SiO2": 28.88,
                "Al2O3": 6.14,
                "CaO": 2.70,
                "Fe2O3": 55.58,
                "SO3": 0.71,
                "Na2O": 1.00,
                "MgO": 0.86,
                "other": 4.11,
                "LOI": 0.02,
            },
            "predominant_phases": ["fayalite", "magnetite"],
        },
        process_requirements={
            "crushing": "reported",
            "milling": "reported",
            "industrial_processing_electricity_kwh_per_kg": None,
            "transport_distance_km": None,
        },
        performance_observations=[
            {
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
                "strength_value_status": "figure_digitized",
                "strength_uncertainty_mpa": 0.15,
            }
            for case in cases
        ],
        system_boundary={
            "type": "foreground experimental inventory",
            "lca_boundary_reported": False,
        },
        allocation={
            "mode": "cut_off_unresolved",
            "authority": (
                "must be selected by deterministic scenario configuration"
            ),
        },
        unresolved_fields=[
            "transport distance",
            "crushing and milling electricity",
            "allocation or avoided-treatment rule",
        ],
        evidence=[
            Evidence(
                "silva2023_copper_slag_performance",
                "Table 3",
                "Mixture proportion of concrete with CS.",
                "table",
            ),
            Evidence(
                "silva2023_copper_slag_performance",
                "Figure 5",
                "Compressive strength of water-curing concrete.",
                "figure_digitized",
            ),
            Evidence(
                "silva2023_copper_slag_performance",
                "Table 4",
                "Water absorption, apparent density, and voids of concretes.",
                "table",
            ),
        ],
        data_status="source_grounded_performance_case",
    )


def main() -> None:
    passports = [build_de_pedro(), build_silva()]
    for passport in passports:
        assert_valid_passport(passport)
    output = ROOT / "data/processed/copper_slag_passports.json"
    output.write_text(
        json.dumps(
            [to_dict(passport) for passport in passports],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "passports": len(passports),
                "output": str(output),
                "replacement_bases": [
                    passport.replacement_basis
                    for passport in passports
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
