import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.background_catalog import iter_jsonld_processes
from solid_waste_lci_agent.factor_store import load_factor_dict


def test_uslci_contains_china_grid_process():
    archive = (
        root
        / "data/background_databases/federal_lca_commons/uslci"
        / "USLCI_current_2026-07-13_JSON-LD.zip"
    )
    records = list(iter_jsonld_processes(archive, "USLCI"))
    assert any(
        record.process_name == "Electricity; at grid"
        and record.location == "China"
        for record in records
    )


def test_factor_registry_loads_fixture_values():
    factors = load_factor_dict(root / "data/factors/screening_factor_registry.csv")
    assert factors["electricity_kgco2e_per_kwh"] == 0.55


def test_electricity_library_nested_metadata_is_indexed():
    archive = (
        root
        / "data/background_databases/federal_lca_commons/uslci"
        / "U.S._electricity_baseline_v1.2025-06.0.zip"
    )
    records = list(iter_jsonld_processes(archive, "U.S. Electricity Baseline"))
    assert len(records) == 771
    assert any(
        record.process_id == "9679bdee-45fe-3d5d-8d45-f69cdefbc5cc"
        and record.process_name
        == "Electricity; at grid; consumption mix - US - US"
        for record in records
    )
