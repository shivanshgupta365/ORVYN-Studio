"""Collect pinned model cards/licenses and join upstream metadata with verified local hashes."""
import hashlib,json,sys,time
from pathlib import Path
from huggingface_hub import HfApi,hf_hub_download
ROOT=Path(__file__).resolve().parents[1]
models=json.loads((ROOT/'models/manifest.json').read_text())['models']+json.loads((ROOT/'models/optional-manifest.json').read_text())['models']
catalog=[];api=HfApi()
for model in models:
    item={**model};receipt=ROOT/'models/cache'/model['id']/'verified.json'
    verified={f['name']:f for f in json.loads(receipt.read_text()).get('files',[])} if receipt.exists() else {}
    item['files']=[{**f,'sha256':verified.get(f['name'],{}).get('sha256') or f.get('sha256'),'integrity_verified':f['name'] in verified} for f in model['files']]
    item['license_documents']=[]
    if not model['repo'].startswith('https:'):
        files=api.list_repo_files(model['repo'],revision=model['revision'])
        selected=[f for f in files if '/' not in f and ('license' in f.lower() or 'notice' in f.lower() or f.lower()=='readme.md')]
        for name in selected:
            path=Path(hf_hub_download(model['repo'],name,revision=model['revision'],local_dir=ROOT/'models/licenses'/model['id']))
            item['license_documents'].append({'name':name,'url':f"https://huggingface.co/{model['repo']}/resolve/{model['revision']}/{name}",'size':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    else:
        license=ROOT/'runtime/realesrgan/LICENSE'
        if license.exists():item['license_documents'].append({'name':'LICENSE','source':'official release archive','sha256':hashlib.sha256(license.read_bytes()).hexdigest()})
    benchmark=ROOT/'reports'/(model['id']+'-benchmark.json')
    item['inference_evidence']=str(benchmark.relative_to(ROOT)) if benchmark.exists() else None
    if 'status' in item:item.pop('status')
    item['availability']='installed_integrity_verified' if receipt.exists() else 'not_verified'
    catalog.append(item);print(model['id']+': '+str(len(item['license_documents']))+' pinned source documents',flush=True)
value={'version':1,'created':time.time(),'models':catalog,'llama_cpp':json.loads((ROOT/'models/editor-runtime.json').read_text()),'note':'Integrity receipts and actual inference reports are separate. Experimental MuseTalk remains disabled pending visual acceptance.'}
(ROOT/'models/downloadable-models.json').write_text(json.dumps(value,indent=2),encoding='utf-8')
print('Complete model catalog written.',flush=True)
