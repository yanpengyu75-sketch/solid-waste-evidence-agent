import json
import pathlib
import sys


root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.copper_slag_lca import (
    CopperSlagScenario,
    break_even_copper_allocation_fraction,
    compute_multi_impact,
    impact_totals,
    qualifies,
)
from solid_waste_lci_agent.factor_store import (
    load_multi_impact_factor_dict,
)
from solid_waste_lci_agent.passport import validate_passport
from solid_waste_lci_agent.schema import WasteValorizationPassport


def _cases():
    return json.loads(
        (
            root
            / "data/raw/public_cases/copper_slag_performance_2023/gold.json"
        ).read_text()
    )


def _factors():
    return load_multi_impact_factor_dict(
        root
        / "data/factors/ecoinvent_3_10_cutoff_cml_v4_8_factor_registry.csv",
        allowed_statuses=("published", "scenario_only"),
    )


def test_figure_digitization_matches_reported_endpoints():
    cases = _cases()
    assert abs(cases[0]["compressive_strength_28d_mpa"] - 28.12) <= 0.15
    assert abs(cases[3]["compressive_strength_28d_mpa"] - 17.17) <= 0.15
    assert abs(cases[0]["compressive_strength_118d_mpa"] - 30.10) <= 0.15
    assert abs(cases[3]["compressive_strength_118d_mpa"] - 23.65) <= 0.15


def test_28d_performance_constraint_selects_only_10pct_waste_mix():
    waste_cases = _cases()[1:]
    qualified = [
        case["mix_id"]
        for case in waste_cases
        if qualifies(
            case,
            strength_age_days=28,
            minimum_strength_mpa=25,
            maximum_water_absorption_pct=10,
            maximum_permeable_voids_pct=20,
        )
    ]
    assert qualified == ["SILVA2023_CS10"]


def test_reported_allocation_decreases_gwp_but_increases_htp():
    cases = _cases()
    factors = _factors()
    scenario = CopperSlagScenario(
        name="reported",
        copper_allocation_fraction=0.0085,
        recycling_direct_gwp_kgco2e_per_kg_slag=0.035345,
    )
    reference = impact_totals(
        compute_multi_impact(cases[0], factors, scenario)
    )
    mix = impact_totals(
        compute_multi_impact(cases[1], factors, scenario)
    )
    assert mix["gwp100"] < reference["gwp100"]
    assert mix["adp_fossil"] < reference["adp_fossil"]
    assert mix["htp_inf"] > reference["htp_inf"]
    assert mix["adp_elements"] > reference["adp_elements"]


def test_htp_allocation_crossover_is_below_reported_fraction():
    cases = _cases()
    threshold = break_even_copper_allocation_fraction(
        cases[1],
        cases[0],
        _factors(),
        CopperSlagScenario(name="threshold"),
        impact_key="htp_inf",
    )
    assert threshold is not None
    assert threshold < 0.0085


def test_passport_rejects_ambiguous_replacement_basis():
    passport = WasteValorizationPassport(
        passport_id="invalid",
        source_id="fixture",
        waste_name="copper slag",
        valorization_route="cement replacement",
        target_product="concrete",
        replaced_material="cement",
        replacement_basis="unspecified",
        functional_unit="1 m3",
        foreground_cases=[{"cement_kg_m3": 1.0}],
    )
    issues = validate_passport(passport)
    assert any("replacement_basis" in issue for issue in issues)
