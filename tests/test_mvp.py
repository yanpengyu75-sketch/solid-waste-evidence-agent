import json, pathlib, sys
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'src'))
from solid_waste_lci_agent.schema import ProcessCase, Material
from solid_waste_lci_agent.normalize import wet_to_dry_mass
from solid_waste_lci_agent.checks import validate_case
from solid_waste_lci_agent.workflow import heuristic_extract

def load_case():
 d=json.loads((root/'data/raw/demo_case.json').read_text()); d['feedstock']=Material(**d['feedstock']); return ProcessCase(**d)

def test_wet_to_dry(): assert wet_to_dry_mass(900,0.1)==810

def test_demo_closure(): assert validate_case(load_case()).passed

def test_extract_demo():
 f=heuristic_extract((root/'data/raw/demo_text.txt').read_text())
 assert any(x.name=='electricity_kwh' and x.value==120 for x in f)
