from __future__ import annotations
import json, pathlib, subprocess, tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
BIN=pathlib.Path('/Applications/ChatGPT.app/Contents/Resources/codex')
text=(ROOT/'data/raw/public_cases/copper_slag_2023/table3_mix_text.txt').read_text(); gold=json.loads((ROOT/'data/raw/public_cases/copper_slag_2023/gold.json').read_text())
fields=list(gold[0])
props={k:{'type':'number'} for k in fields}
schema={'type':'object','properties':{'cases':{'type':'array','items':{'type':'object','properties':props,'required':fields,'additionalProperties':False}}},'required':['cases'],'additionalProperties':False}
prompt='''Extract every row from this published Table 3 transcription. Preserve all numeric values exactly. Do not infer or aggregate. Return only JSON matching the schema.\n\nSOURCE:\n'''+text
with tempfile.TemporaryDirectory(prefix='copper_benchmark_') as td:
 td=pathlib.Path(td); sp=td/'schema.json'; op=td/'out.json'; sp.write_text(json.dumps(schema))
 cmd=[str(BIN),'-a','never','-s','read-only','-C',str(ROOT),'exec','--ephemeral','--skip-git-repo-check','--output-schema',str(sp),'-o',str(op),prompt]
 p=subprocess.run(cmd,text=True,capture_output=True,timeout=300)
 if p.returncode: raise SystemExit((p.stderr or p.stdout)[-3000:])
 pred=json.loads(op.read_text())
rows=pred.get('cases',[]); exact=total=0
for i,g in enumerate(gold):
 p=rows[i] if i<len(rows) else {}
 for k in fields: total+=1; exact+=int(p.get(k)==g[k])
report={'source':'De Pedro et al. 2023 Buildings Table 3','gold_rows':len(gold),'predicted_rows':len(rows),'field_exact_match':exact/total,'field_exact':exact,'field_total':total}
(ROOT/'results/copper_slag_extraction_benchmark.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)); (ROOT/'results/copper_slag_extraction_prediction.json').write_text(json.dumps(pred,ensure_ascii=False,indent=2)); print(json.dumps(report,ensure_ascii=False,indent=2))
