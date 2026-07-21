from __future__ import annotations
import json, pathlib, subprocess, tempfile, re

ROOT=pathlib.Path(__file__).resolve().parents[1]
BIN=pathlib.Path('/Applications/ChatGPT.app/Contents/Resources/codex')
text=(ROOT/'data/raw/public_cases/shi2021_gpc_s3_table.txt').read_text()
gold=json.loads((ROOT/'data/raw/public_cases/shi2021_gpc_gold.json').read_text())
schema={
  'type':'object','properties':{'cases':{'type':'array','items':{
    'type':'object','properties':{
      'strength_grade':{'type':'string'},'mix_id':{'type':'string'},
      'CNaOH_mol_L':{'type':'number'},'SS_SH':{'type':'number'},'S_F':{'type':'number'},
      'coarse_aggregate_kg_m3':{'type':'number'},'fine_aggregate_kg_m3':{'type':'number'},
      'fly_ash_kg_m3':{'type':'number'},'water_kg_m3':{'type':'number'},
      'NaOH_kg_m3':{'type':'number'},'sodium_silicate_kg_m3':{'type':'number'}
    },'required':['strength_grade','mix_id','CNaOH_mol_L','SS_SH','S_F','coarse_aggregate_kg_m3','fine_aggregate_kg_m3','fly_ash_kg_m3','water_kg_m3','NaOH_kg_m3','sodium_silicate_kg_m3'],'additionalProperties':False
  }},'source_notes':{'type':'array','items':{'type':'string'}}},
  'required':['cases','source_notes'],'additionalProperties':False
}
prompt='''Extract the 12 data rows from the supplied transcription of a published supplementary table. Do not infer, interpolate, or reorder values. Preserve Mix10, Mix11, and Mix12 exactly as labels. Return only the required JSON schema. The source notes may mention that the table is Supplementary Table S3.\n\nSOURCE:\n'''+text
with tempfile.TemporaryDirectory(prefix='public_benchmark_') as td:
    td=pathlib.Path(td); sp=td/'schema.json'; op=td/'out.json'; sp.write_text(json.dumps(schema))
    cmd=[str(BIN),'-a','never','-s','read-only','-C',str(ROOT),'exec','--ephemeral','--skip-git-repo-check','--output-schema',str(sp),'-o',str(op),prompt]
    proc=subprocess.run(cmd,text=True,capture_output=True,timeout=300)
    if proc.returncode != 0:
        raise SystemExit((proc.stderr or proc.stdout)[-3000:])
    pred=json.loads(op.read_text())

pmap={x.get('mix_id'):x for x in pred.get('cases',[])}
fields=[k for k in gold[0] if k!='mix_id']
rows=[]; exact=0; total=0
for g in gold:
    p=pmap.get(g['mix_id'],{})
    row={'mix_id':g['mix_id'],'found':g['mix_id'] in pmap}
    for k in fields:
        total+=1
        ok=(k in p and p[k]==g[k])
        row[k]=ok
        exact+=int(ok)
    rows.append(row)
report={'source':'Shi et al. 2021 Supplementary Table S3','gold_rows':len(gold),'predicted_rows':len(pred.get('cases',[])),'field_exact_match':exact/max(total,1),'field_exact':exact,'field_total':total,'row_match':sum(r['found'] for r in rows)/len(gold),'rows':rows,'source_notes':pred.get('source_notes',[])}
(ROOT/'results/public_extraction_benchmark.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
(ROOT/'results/public_extraction_prediction.json').write_text(json.dumps(pred,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2))
