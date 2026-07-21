from __future__ import annotations
import json, pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
import pandas as pd
cases=json.loads((ROOT/'data/raw/public_cases/shi2021_gpc_gold.json').read_text())
f=json.loads((ROOT/'data/raw/public_cases/shi2021_gpc_factors.json').read_text())
raw=f['raw_material_kgco2e_per_kg']; tr=f['transport_kgco2e_per_tkm']; dist=f['transport_distance_km']
rows=[]
for c in cases:
    impacts={
      'coarse_aggregate':c['coarse_aggregate_kg_m3']*raw['coarse_aggregate'],
      'fine_aggregate':c['fine_aggregate_kg_m3']*raw['fine_aggregate'],
      'fly_ash':c['fly_ash_kg_m3']*raw['fly_ash'],
      'water':c['water_kg_m3']*raw['water'],
      'NaOH':c['NaOH_kg_m3']*raw['sodium_hydroxide'],
      'sodium_silicate':c['sodium_silicate_kg_m3']*raw['sodium_silicate'],
      'transport_aggregates':(c['coarse_aggregate_kg_m3']+c['fine_aggregate_kg_m3'])/1000*dist['aggregates']*tr['aggregates'],
      'transport_fly_ash':c['fly_ash_kg_m3']/1000*dist['fly_ash']*tr['fly_ash'],
      'transport_NaOH':c['NaOH_kg_m3']/1000*dist['sodium_hydroxide']*tr['sodium_hydroxide'],
      'transport_sodium_silicate':c['sodium_silicate_kg_m3']/1000*dist['sodium_silicate']*tr['sodium_silicate'],
      'elevated_curing':f['elevated_curing_kgco2e_per_m3'],
    }
    rows.append({**c,'partial_gwp_kgco2e_m3':sum(impacts.values()),**{f'impact_{k}':v for k,v in impacts.items()},'input_mass_kg_m3':sum(c[k] for k in ['coarse_aggregate_kg_m3','fine_aggregate_kg_m3','fly_ash_kg_m3','water_kg_m3','NaOH_kg_m3','sodium_silicate_kg_m3'])})
df=pd.DataFrame(rows)
df['rank_within_grade']=df.groupby('strength_grade')['partial_gwp_kgco2e_m3'].rank(method='min')
df.to_csv(ROOT/'results/shi2021_gpc_screening_results.csv',index=False)
summary=[]
for grade,g in df.groupby('strength_grade'):
 best=g.sort_values('partial_gwp_kgco2e_m3').iloc[0]
 summary.append({'strength_grade':grade,'n':len(g),'best_mix':best['mix_id'],'best_partial_gwp':best['partial_gwp_kgco2e_m3'],'highest_partial_gwp':g['partial_gwp_kgco2e_m3'].max()})
(ROOT/'results/shi2021_gpc_screening_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
