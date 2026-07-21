import json, pathlib, sys
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'src'))
from solid_waste_lci_agent.schema import ProcessCase, Material
from solid_waste_lci_agent.workflow import run_workflow
from solid_waste_lci_agent.evaluate import field_accuracy, downstream_summary

data=json.loads((root/'data/raw/demo_case.json').read_text())
case=ProcessCase(**{**data, 'feedstock':Material(**data['feedstock'])})
text=(root/'data/raw/demo_text.txt').read_text()
results=[]
for method in ['manual_fixture','schema_only','agent']:
    r=run_workflow(case, method=method, text=text)
    results.append(r)
    print(method, 'physical_pass=', r.validation.passed, 'gwp=', None if not r.lca else r.lca.impacts['GWP_kgCO2e_per_functional_unit'])
    print('  extraction=', field_accuracy(r.extracted_fields, {'wet_mass_kg':900,'moisture_mass_fraction':0.10,'additive_mass_kg':90,'electricity_kwh':120,'transport_tkm':45,'product_mass_kg':900}))
print('summary=', downstream_summary(results))
(root/'results/demo_results.json').write_text(json.dumps([r.__dict__ for r in results], default=lambda o:o.__dict__, ensure_ascii=False, indent=2))
print('saved', root/'results/demo_results.json')
