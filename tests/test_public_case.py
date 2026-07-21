import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.concrete_lca import compute_partial_gwp


def test_public_case_has_twelve_gold_rows():
    cases = json.loads((root / "data/raw/public_cases/shi2021_gpc_gold.json").read_text())
    assert len(cases) == 12
    assert cases[0]["mix_id"] == "Mix 1"
    assert cases[-1]["mix_id"] == "Mix12"


def test_public_case_screening_is_positive():
    cases = json.loads((root / "data/raw/public_cases/shi2021_gpc_gold.json").read_text())
    factors = json.loads((root / "data/raw/public_cases/shi2021_gpc_factors.json").read_text())
    impacts = compute_partial_gwp(cases[0], factors)
    assert impacts["sodium_silicate"] > 0
    assert sum(impacts.values()) > 0
