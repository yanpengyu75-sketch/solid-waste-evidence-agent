import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
import pandas as pd

src=ROOT/'data/external/uci_concrete/Concrete_Data.xlsx'
df=pd.read_excel(src)
df.columns=['cement','slag','fly_ash','water','superplasticizer','coarse_aggregate','fine_aggregate','age_days','strength_mpa']
components=['cement','slag','fly_ash','water','superplasticizer','coarse_aggregate','fine_aggregate']
df['total_mass_kg_m3']=df[components].sum(axis=1)
df['waste_binder_fraction']=(df['slag']+df['fly_ash'])/(df['cement']+df['slag']+df['fly_ash']).replace(0,float('nan'))
# Transparent software-test factors only; publication version must replace with sourced factors.
factors={'cement':0.85,'slag':0.10,'fly_ash':0.03,'water':0.0003,'superplasticizer':2.0,'coarse_aggregate':0.005,'fine_aggregate':0.005}
df['screening_gwp_kgco2e_m3']=sum(df[c]*factors[c] for c in components)
df['qualified_40mpa']=df['strength_mpa']>=40
qualified=df[df['qualified_40mpa'] & ((df['slag']+df['fly_ash'])>0)].copy()
qualified=qualified.sort_values(['screening_gwp_kgco2e_m3','waste_binder_fraction'],ascending=[True,False])
qualified.insert(0,'case_id',[f'UCI_{i:04d}' for i in qualified.index])
outcols=['case_id']+components+['age_days','strength_mpa','total_mass_kg_m3','waste_binder_fraction','screening_gwp_kgco2e_m3','qualified_40mpa']
all_out=ROOT/'data/processed/uci_concrete_screening_all.csv'
top_out=ROOT/'data/processed/uci_concrete_top20_qualified.csv'
df[outcols[1:]].to_csv(all_out,index_label='source_row')
qualified[outcols].head(20).to_csv(top_out,index=False)
summary={
 'source_rows':len(df),
 'rows_with_slag_or_fly_ash':int(((df['slag']+df['fly_ash'])>0).sum()),
 'qualified_ge_40mpa_with_waste':len(qualified),
 'best_case_id':qualified.iloc[0]['case_id'] if len(qualified) else None,
 'best_strength_mpa':float(qualified.iloc[0]['strength_mpa']) if len(qualified) else None,
 'best_screening_gwp':float(qualified.iloc[0]['screening_gwp_kgco2e_m3']) if len(qualified) else None,
 'note':'screening factors are software-test fixtures and are not publication evidence'
}
import json
(ROOT/'results/uci_downstream_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
print('saved',top_out)
