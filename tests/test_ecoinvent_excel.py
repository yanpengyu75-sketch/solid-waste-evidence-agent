import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.ecoinvent_excel import (
    find_cumulative_impact_matrix,
    find_cumulative_impacts,
)


def test_extracts_naoh_factor_from_user_provided_table():
    workbook = (
        root
        / "data/background_databases/user_provided/ecoinvent_cumulative_lcia"
        / "Cut-off Cumulative LCIA v3.10.xlsx"
    )
    selectors = [
        {
            "factor_key": "naoh",
            "activity_name": "market for sodium hydroxide, without water, in 50% solution state",
            "geography": "RoW",
            "reference_product": "sodium hydroxide, without water, in 50% solution state",
        }
    ]
    records = find_cumulative_impacts(workbook, selectors)
    assert 1.4 < records["naoh"].impact_value < 1.6


def test_geography_fallback_extracts_v39_global_naoh():
    workbook = (
        root
        / "data/background_databases/user_provided/ecoinvent_cumulative_lcia"
        / "Cut-off+Cumulative+LCIA+v3.9.xlsx"
    )
    selectors = [
        {
            "factor_key": "naoh",
            "activity_name": "market for sodium hydroxide, without water, in 50% solution state",
            "geographies": ["RoW", "GLO"],
            "reference_product": "sodium hydroxide, without water, in 50% solution state",
        }
    ]
    records = find_cumulative_impacts(workbook, selectors)
    assert records["naoh"].geography == "GLO"
    assert 1.2 < records["naoh"].impact_value < 1.4


def test_extracts_multiple_cml_indicators_in_one_scan():
    workbook = (
        root
        / "data/background_databases/user_provided/ecoinvent_cumulative_lcia"
        / "Cut-off Cumulative LCIA v3.10.xlsx"
    )
    selectors = [
        {
            "factor_key": "cement",
            "activity_name": "market for cement, Portland",
            "geography": "RoW",
            "reference_product": "cement, Portland",
        }
    ]
    indicators = [
        {
            "impact_key": "gwp100",
            "method": "CML v4.8 2016 no LT",
            "category": "climate change no LT",
            "indicator": "global warming potential (GWP100) no LT",
        },
        {
            "impact_key": "htp_inf",
            "method": "CML v4.8 2016 no LT",
            "category": "human toxicity no LT",
            "indicator": "human toxicity (HTP inf) no LT",
        },
    ]
    records = find_cumulative_impact_matrix(
        workbook, selectors, indicators
    )
    assert records[("cement", "gwp100")].impact_value > 0
    assert records[("cement", "htp_inf")].impact_value > 0
