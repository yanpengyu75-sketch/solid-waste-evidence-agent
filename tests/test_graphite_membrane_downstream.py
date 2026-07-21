import csv
import json
import pathlib
import sys


root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.factor_store import (
    load_multi_impact_factor_dict,
)
from solid_waste_lci_agent.graphite_membrane_lca import (
    IMPACT_KEYS,
    GraphiteMembraneScenario,
    break_even_waste_processing_kwh_per_kg,
    impacts_per_m2,
    impacts_per_m3_treated,
    qualifies,
    required_lifetime_ratio_to_match,
)


def _cases():
    return json.loads(
        (
            root
            / "data/raw/public_cases/graphite_tailings_membrane_2026/gold.json"
        ).read_text()
    )


def _factors(version="ecoinvent_3_10"):
    return load_multi_impact_factor_dict(
        root
        / "data/factors"
        / f"{version}_cutoff_graphite_membrane_cml_factor_registry.csv"
    )


def test_compositions_close_on_one_hundred_percent_basis():
    for case in _cases():
        total = (
            case["gt_wt_pct"]
            + case["fa_wt_pct"]
            + case["ba_wt_pct"]
        )
        assert abs(total - 100) <= 0.02


def test_r3_63_has_highest_reported_steady_flux():
    cases = _cases()
    highest = max(
        cases, key=lambda case: case["steady_flux_l_m2_h"]
    )
    assert highest["sample_code"] == "GTCM-R3.63"


def test_source_narrative_and_table_frr_are_not_silently_harmonized():
    cases = _cases()
    narrative = [
        case
        for case in cases
        if case["chemical_frr_narrative_lower_bound_pct"] >= 90
    ]
    table_strict = [
        case
        for case in cases
        if qualifies(case, minimum_chemical_frr_pct=90)
    ]
    assert len(narrative) == 4
    assert [case["sample_code"] for case in table_strict] == [
        "GTCM-R3.63"
    ]


def test_all_formulations_meet_reported_rejection_functional_unit():
    assert all(qualifies(case) for case in _cases())


def test_functional_unit_reverses_gwp_choice():
    cases = _cases()
    factors = _factors()
    scenario = GraphiteMembraneScenario(name="base")
    best_m2 = min(
        cases,
        key=lambda case: impacts_per_m2(
            case, factors, scenario
        )["gwp100"],
    )
    best_m3 = min(
        cases,
        key=lambda case: impacts_per_m3_treated(
            case, factors, scenario
        )["gwp100"],
    )
    assert best_m2["sample_code"] == "GTCM-R1.24"
    assert best_m3["sample_code"] == "GTCM-R3.63"


def test_r1_24_requires_more_than_eleven_times_reference_lifetime():
    cases = _cases()
    ratio = required_lifetime_ratio_to_match(
        cases[-1],
        cases[0],
        _factors(),
        GraphiteMembraneScenario(name="base"),
        impact_key="gwp100",
    )
    assert ratio > 11


def test_waste_processing_crossover_is_below_point_one_kwh_per_kg():
    cases = _cases()
    threshold = break_even_waste_processing_kwh_per_kg(
        cases[-1],
        cases[0],
        _factors(),
        impact_key="gwp100",
    )
    assert threshold is not None
    assert 0.03 < threshold < 0.031


def test_passport_retains_three_source_conflicts():
    passport = json.loads(
        (
            root / "data/processed/graphite_membrane_passport.json"
        ).read_text()
    )
    unresolved = " ".join(passport["unresolved_fields"]).lower()
    assert "200" in unresolved and "1000" in unresolved
    assert "r3.61" in unresolved and "r3.63" in unresolved
    assert "chemical frr conflict" in unresolved


def test_both_factor_registries_cover_four_flows_and_impacts():
    expected_flows = {
        "electricity_cn_medium_voltage",
        "bauxite_market",
        "aluminium_oxide_non_metallurgical",
        "maize_starch_market",
    }
    for version in ("ecoinvent_3_9_1", "ecoinvent_3_10"):
        path = (
            root
            / "data/factors"
            / f"{version}_cutoff_graphite_membrane_cml_factor_registry.csv"
        )
        rows = list(csv.DictReader(path.open(encoding="utf-8")))
        assert len(rows) == 16
        assert {row["factor_key"] for row in rows} == expected_flows
        assert {row["impact_key"] for row in rows} == set(
            IMPACT_KEYS
        )


def test_factorial_scan_keeps_r3_63_best_per_treated_volume():
    summary = json.loads(
        (
            root
            / "results/graphite_membrane_downstream_summary.json"
        ).read_text()
    )
    sensitivity = summary["sensitivity"]
    assert sensitivity["factorial_scenarios"] == 162
    assert sensitivity["case_evaluations"] == 648
    for impact_key in IMPACT_KEYS:
        assert sensitivity["best_mix_frequency"]["m3"][
            impact_key
        ] == {"GTCM-R3.63-1300C": 162}


def test_stored_model_extraction_preserves_conflicts_and_decision():
    benchmark = json.loads(
        (
            root
            / "results/graphite_membrane_extraction_benchmark.json"
        ).read_text()
    )
    assert benchmark["numeric_field_exact_match"] == 1.0
    assert benchmark["all_conflicts_detected"]
    assert benchmark["downstream_decision"]["decision_exact"]
    assert (
        benchmark[
            "lifetime_crossover_gwp_R1_24_vs_R3_63"
        ]["absolute_error"]
        == 0
    )
