import json, pathlib
import sys
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src'))
from solid_waste_lci_agent.concrete_lca import compute_partial_gwp

gpc=json.loads((root/'data/raw/public_cases/shi2021_gpc_gold.json').read_text())
opc=json.loads((root/'data/raw/public_cases/shi2021_gpc_opc_gold.json').read_text())
f=json.loads((root/'data/raw/public_cases/shi2021_gpc_factors.json').read_text())
raw=f['raw_material_kgco2e_per_kg']; tr=f['transport_kgco2e_per_tkm']; dist=f['transport_distance_km']
rows=[]
for g,o in zip(gpc,opc):
  op={
   'cement':o['cement_kg_m3']*0.731,
   'coarse_aggregate':o['coarse_aggregate_kg_m3']*raw['coarse_aggregate'],
   'fine_aggregate':o['fine_aggregate_kg_m3']*raw['fine_aggregate'],
   'water':o['water_kg_m3']*raw['water'],
   'water_reducer':o['water_reducer_kg_m3']*3.0,
   'transport_aggregates':(o['coarse_aggregate_kg_m3']+o['fine_aggregate_kg_m3'])/1000*20*0.149,
   'transport_cement':o['cement_kg_m3']/1000*300*0.149,
  }
  g_imp=compute_partial_gwp(g,f)
  rows.append({'strength_grade':g['strength_grade'],'mix_id_gpc':g['mix_id'],'mix_id_opc':o['mix_id'],'gpc_partial_gwp':sum(g_imp.values()),'opc_partial_gwp':sum(op.values()),'difference_gpc_minus_opc':sum(g_imp.values())-sum(op.values())})
(root/'results/gpc_opc_screening_comparison.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
print(json.dumps(rows,ensure_ascii=False,indent=2))
