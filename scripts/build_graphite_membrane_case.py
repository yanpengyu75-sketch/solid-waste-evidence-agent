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
CASE_DIR = (
    ROOT
    / "data/raw/public_cases/graphite_tailings_membrane_2026"
)

COMPOSITIONS = [
    ("GTCM-R3.63", 3.63, 5.88, 5.88, 88.24),
    ("GTCM-R2.05", 2.05, 11.76, 11.76, 76.47),
    ("GTCM-R1.51", 1.51, 17.65, 17.65, 64.71),
    ("GTCM-R1.24", 1.24, 23.53, 23.53, 52.94),
]

FLUX = {
    "GTCM-R3.63": (2844.43, 909.66, 2446.21, 2559.99),
    "GTCM-R2.05": (2361.09, 558.47, 2006.93, 2101.37),
    "GTCM-R1.51": (2137.78, 246.60, 1795.74, 1881.25),
    "GTCM-R1.24": (1891.77, 79.99, 1570.171, 1645.84),
}


def build_cases() -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for code, ratio, gt, fa, ba in COMPOSITIONS:
        j0, js, jp, jc = FLUX[code]
        cases.append(
            {
                "mix_id": f"{code}-1300C",
                "sample_code": code,
                "al2o3_sio2_molar_ratio": ratio,
                "gt_wt_pct": gt,
                "fa_wt_pct": fa,
                "ba_wt_pct": ba,
                "total_waste_wt_pct": gt + fa,
                "starch_phr": 5.0,
                "sintering_temperature_c": 1300,
                "transmembrane_pressure_bar": 1.0,
                "initial_water_flux_l_m2_h": j0,
                "steady_flux_l_m2_h": js,
                "physical_cleaned_flux_l_m2_h": jp,
                "chemical_cleaned_flux_l_m2_h": jc,
                "physical_frr_pct": jp / j0 * 100,
                "chemical_frr_pct": jc / j0 * 100,
                "chemical_frr_narrative_lower_bound_pct": 90.0,
                "chemical_frr_consistency_status": (
                    "conflict: Section 3.5 states all FRRchem >=90%; "
                    "Table 3-derived Jc/J0 values are approximately "
                    "90%, 89%, 88% and 87%"
                ),
                "oil_rejection_lower_bound_pct": (
                    99.1 if code == "GTCM-R3.63" else 98.0
                ),
                "oil_rejection_status": (
                    "reported_exact"
                    if code == "GTCM-R3.63"
                    else "reported_above_98"
                ),
                "feed_concentration_mg_l": None,
                "feed_concentration_status": (
                    "conflict: main text/abstract 200 mg/L; "
                    "Table 3 1000 mg/L"
                ),
            }
        )
    return cases


def build_passport(cases: list[dict[str, object]]):
    return WasteValorizationPassport(
        passport_id="WVP_LI_2026_GRAPHITE_TAILINGS_MEMBRANE",
        source_id="li2026_graphite_tailings_ceramic_membrane",
        waste_name="graphite tailings and fly ash",
        valorization_route=(
            "co-pressed and co-sintered ceramic membrane support for "
            "oil-water separation"
        ),
        target_product="asymmetric ceramic membrane",
        replaced_material="bauxite-rich virgin ceramic support feed",
        replacement_basis="mass",
        functional_unit=(
            "1 m2 membrane at 1300 C; downstream scenario: 1 m3 "
            "treated oily wastewater meeting >=98% rejection"
        ),
        foreground_cases=cases,
        material_properties={
            "graphite_tailings_d50_um": 42.16,
            "fly_ash_d50_um": 10.74,
            "bauxite_d50_um": 1.21,
            "alumina_layer_powder_d50_nm": 291,
            "graphite_tailings_major_oxides_wt_pct": {
                "SiO2": 54.33,
                "Al2O3": 12.73,
                "CaO": 12.71,
                "Fe2O3": 6.69,
            },
        },
        process_requirements={
            "sieving_mesh": 200,
            "mixing_and_grinding_min": 25,
            "support_pressing_mpa": 40,
            "co_pressing_mpa": 20,
            "co_pressing_min": 1,
            "drying_c": 60,
            "final_drying_min": 30,
            "sintering_c": 1300,
            "heating_rate_c_min": "2-5",
            "holding_h": "1-2",
            "paper_firing_energy_range_kwh_kg": [0.55, 0.83],
            "paper_representative_firing_energy_kwh_kg": 0.8,
            "paper_support_areal_mass_kg_m2": [4.0, 5.0],
            "alumina_layer_mass_g_per_30mm_disc": 0.05,
        },
        performance_observations=cases,
        system_boundary={
            "manufacturing_screen": "raw materials plus firing",
            "downstream_screen": (
                "manufacturing amortized over scenario lifetime plus "
                "ideal hydraulic pumping at 1 bar"
            ),
            "excluded": [
                "ethanol quantity",
                "PVA spray quantity",
                "mixing, pressing, polishing and module assembly energy",
                "cleaning chemicals",
                "end of life",
            ],
        },
        allocation={
            "mode": "cut_off",
            "graphite_tailings_upstream": 0.0,
            "fly_ash_upstream": 0.0,
            "authority": (
                "deterministic screening scenario; processing energy "
                "is added separately"
            ),
        },
        unresolved_fields=[
            (
                "feed concentration conflict: abstract/methods report "
                "200 mg/L while Table 3 reports 1000 mg/L"
            ),
            (
                "sample-code conflict: Table 3 prints GTCM-R3.61 "
                "while the formulation and surrounding text use R3.63"
            ),
            (
                "chemical FRR conflict: narrative says all values are "
                "at least 90%, while Table 3-derived Jc/J0 values are "
                "approximately 90%, 89%, 88% and 87%"
            ),
            "membrane service lifetime and multi-cycle stability",
            "exact rejection values for R2.05, R1.51 and R1.24",
            "ethanol and PVA quantities",
            "industrial mixing, pressing and module-assembly energy",
            "cleaning chemical inventory",
        ],
        evidence=[
            Evidence(
                "li2026_graphite_tailings_ceramic_membrane",
                "Table 1",
                "Various sample codes and components in the GTS.",
                "table",
            ),
            Evidence(
                "li2026_graphite_tailings_ceramic_membrane",
                "Section 3.5 and Table 3",
                (
                    "The narrative reports FRRchem >=90% for all "
                    "membranes, but the tabulated Jc/J0 values imply "
                    "approximately 90%, 89%, 88% and 87%."
                ),
                "table",
            ),
            Evidence(
                "li2026_graphite_tailings_ceramic_membrane",
                "Section 3.6",
                (
                    "Representative firing energy 0.8 kWh kg-1 and "
                    "support areal mass about 4-5 kg m-2."
                ),
                "text",
            ),
        ],
        data_status="source_grounded_with_reported_conflict",
    )


def main() -> None:
    CASE_DIR.mkdir(parents=True, exist_ok=True)
    cases = build_cases()
    (CASE_DIR / "gold.json").write_text(
        json.dumps(cases, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    passport = build_passport(cases)
    assert_valid_passport(passport)
    passport_path = (
        ROOT / "data/processed/graphite_membrane_passport.json"
    )
    passport_path.write_text(
        json.dumps(to_dict(passport), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    case_text = [
        "Source: Li et al. 2026, Chemical Engineering Journal 527, 171733.",
        "DOI: 10.1016/j.cej.2025.171733.",
        "",
        (
            "Table 1 fields: sample_code, R, GT wt%, FA wt%, BA wt%, "
            "starch phr."
        ),
    ]
    for case in cases:
        case_text.append(
            ", ".join(
                str(case[key])
                for key in [
                    "sample_code",
                    "al2o3_sio2_molar_ratio",
                    "gt_wt_pct",
                    "fa_wt_pct",
                    "ba_wt_pct",
                    "starch_phr",
                ]
            )
        )
    case_text.extend(
        [
            "",
            (
                "Methods and conclusion: the oily-water feed is 200 mg/L "
                "at 24 +/- 2 C and the transmembrane pressure is 1 bar."
            ),
            (
                "Section 3.5 narrative: FRRphys is at least 82% and "
                "FRRchem is at least 90% across all membranes."
            ),
            (
                "Table 3 fields: printed sample code, liquid "
                "concentration, J0, Js, Jp, Jc at 1300 C and 1 bar. "
                "Table 3 reports 1000 mg/L. Its first row is printed as "
                "GTCM-R3.61-1300C, whereas Table 1 and the surrounding "
                "text use GTCM-R3.63."
            ),
        ]
    )
    for index, case in enumerate(cases):
        table_code = (
            "GTCM-R3.61"
            if index == 0
            else case["sample_code"]
        )
        case_text.append(
            ", ".join(
                [
                    table_code,
                    "1000",
                    str(case["initial_water_flux_l_m2_h"]),
                    str(case["steady_flux_l_m2_h"]),
                    str(case["physical_cleaned_flux_l_m2_h"]),
                    str(case["chemical_cleaned_flux_l_m2_h"]),
                ]
            )
        )
    (CASE_DIR / "case_text.txt").write_text(
        "\n".join(case_text) + "\n",
        encoding="utf-8",
    )
    (CASE_DIR / "README.md").write_text(
        """# Li et al. 2026 graphite-tailings ceramic membrane case

Source: Li et al. (2026), *Preparation and application of ceramic
membranes incorporating graphite tailings for oil wastewater treatment*,
Chemical Engineering Journal 527, 171733.
DOI: 10.1016/j.cej.2025.171733.

The gold file contains the four 1300 C membrane compositions for which
Table 3 reports exact filtration and cleaning fluxes. The paper reports all
four rejection trajectories stabilizing above 98%, and gives 99.1% exactly
for R3.63. A source inconsistency is retained rather than silently resolved:
the abstract/methods state a 200 mg/L emulsion while Table 3 states 1000 mg/L.
Table 3 also prints R3.61 where the formulation and surrounding text use
R3.63. Finally, Section 3.5 states that all chemical flux-recovery ratios are
at least 90%, whereas direct calculation from Table 3 gives approximately
90%, 89%, 88% and 87%. Both evidence paths remain available to the downstream
screen rather than being silently harmonized.

The manufacturing screen uses the paper's 4-5 kg m-2 support mass and
0.55-0.83 kWh kg-1 firing-energy range. Missing lifetime, cleaning-chemical,
ethanol, PVA and module-assembly data remain explicit scenario gaps.
""",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "cases": len(cases),
                "gold": str(CASE_DIR / "gold.json"),
                "passport": str(passport_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
