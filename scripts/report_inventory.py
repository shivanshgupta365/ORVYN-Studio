"""Reconcile model source metadata with local receipts and measured inference reports."""
import json
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
models=json.loads((ROOT/'models/manifest.json').read_text())['models']
models+=json.loads((ROOT/'models/optional-manifest.json').read_text())['models']
rows=[]
for m in models:
    receipt=ROOT/'models/cache'/m['id']/'verified.json'
    storage=ROOT/m['storage'] if m.get('storage') else ROOT/'models/cache'/m['id']
    present=all((storage/f['name']).is_file() and (storage/f['name']).stat().st_size==f['size'] for f in m['files'])
    report=ROOT/'reports'/f"{m['id']}-benchmark.json"
    result=json.loads(report.read_text()) if report.exists() else {'status':'not_tested'}
    rows.append(dict(id=m['id'],source=m['repo'],license=m['license'],bytes=m['size'],revision=m['revision'],integrity_verified=receipt.exists() and present,inference=result.get('status'),benchmark=str(report.relative_to(ROOT)),visual_review=result.get('visual_review'),metrics=result.get('metrics',{})))
(ROOT/'reports/model-inventory.json').write_text(json.dumps({'recorded_at':time.time(),'models':rows},indent=2))
lines=['# Model source and license report','','Exact file URLs, sizes and published SHA256 hashes are in `models/manifest.json`; the NCNN upscaler is in `models/optional-manifest.json`. Local verification receipts retain calculated hashes for every installed file. Installation and real inference are separate checks.','','| Engine | Source license | Download GB | Revision |','| --- | --- | ---: | --- |']
lines += [f"| {r['id']} | {r['license']} | {r['bytes']/1e9:.3f} | {r['revision']} |" for r in rows]
lines += ['','SDXL uses CreativeML Open RAIL++-M terms with use restrictions. LTX uses the custom LTXV Open Weights 0.X license, including its commercial revenue threshold. Saved upstream license texts and cards are under `docs/model-sources`. Keep their notices when distributing software or weights.','','Wan is the original Comfy-Org repack of Wan-AI 2.2 TI2V-5B. ACE-Step uses the official Comfy-Org 1.5 turbo split workflow, including both Qwen text encoders. No unverified community checkpoints advertised as uncensored were installed.','','The Real-ESRGAN release did not publish a SHA256. Its manifest explicitly records a digest calculated from the official downloaded archive, whose CRC was also checked. This is not a publisher-signed checksum.','','Current installation, inference and memory evidence: `reports/model-inventory.json` and individual benchmark reports. A numerical inference pass is not a visual-quality guarantee.']
(ROOT/'docs/MODELS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps([{k:r[k] for k in ('id','integrity_verified','inference')} for r in rows]))
