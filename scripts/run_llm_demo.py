import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from solid_waste_lci_agent.evaluate import field_accuracy
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.schema import Material, ProcessCase
from solid_waste_lci_agent.workflow import run_workflow

data = json.loads((root / "data/raw/demo_case.json").read_text())
case = ProcessCase(**{**data, "feedstock": Material(**data["feedstock"])})
text = (root / "data/raw/demo_text.txt").read_text()
client = LLMClient()

print("client_mode=", client.mode)
result = run_workflow(case, method="agent", text=text, client=client)
gold = {
    "wet_mass_kg": 900,
    "moisture_mass_fraction": 0.10,
    "additive_mass_kg": 90,
    "electricity_kwh": 120,
    "transport_tkm": 45,
    "product_mass_kg": 900,
}
report = {
    "method": result.method,
    "client_mode": client.mode,
    "fields": [x.__dict__ for x in result.extracted_fields],
    "field_metrics": field_accuracy(result.extracted_fields, gold),
    "physical_pass": result.validation.passed,
    "mass_closure_error": result.validation.mass_closure_error,
    "gwp": None if not result.lca else result.lca.impacts["GWP_kgCO2e_per_functional_unit"],
    "audit_log": result.audit_log,
}
(root / "results/llm_demo_result.json").write_text(
    json.dumps(report, default=lambda o: o.__dict__, ensure_ascii=False, indent=2)
)
print(json.dumps(report, default=lambda o: o.__dict__, ensure_ascii=False, indent=2))
