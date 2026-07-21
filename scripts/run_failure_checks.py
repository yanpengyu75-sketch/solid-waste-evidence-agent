import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.checks import validate_case
from solid_waste_lci_agent.schema import Material, ProcessCase

data = json.loads((root / "data/raw/demo_case.json").read_text())
data["product_mass_kg"] = 700.0
case = ProcessCase(**{**data, "feedstock": Material(**data["feedstock"])})
result = validate_case(case)
report = {
    "passed": result.passed,
    "mass_closure_error": result.mass_closure_error,
    "elemental_closure_error": result.elemental_closure_error,
    "issues": result.issues,
}
(root / "results/failure_check_result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps(report, ensure_ascii=False, indent=2))
