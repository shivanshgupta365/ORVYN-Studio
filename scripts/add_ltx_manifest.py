"""Resolve the official distilled checkpoint and its Apache-2.0 T5 dependency."""
import json
from pathlib import Path
from huggingface_hub import HfApi
ROOT=Path(__file__).resolve().parents[1]
api=HfApi()
sources=[('Lightricks/LTX-Video','8984fa25007f376c1a299016d0957a37a2f797bb','ltxv-2b-0.9.6-distilled-04-25.safetensors'),('comfyanonymous/flux_text_encoders','6af2a98e3f615bdfa612fbd85da93d1ed5f69ef5','t5xxl_fp8_e4m3fn_scaled.safetensors')]
files=[]
for repo,revision,name in sources:
    info=api.model_info(repo,revision=revision,files_metadata=True)
    if info.gated:raise RuntimeError('Gated access requires user action')
    f=next(f for f in info.siblings if f.rfilename==name)
    if not f.lfs:raise RuntimeError('Expected an independently verifiable LFS digest')
    files.append(dict(name=name,size=f.size,sha256=f.lfs.sha256,git_blob=f.blob_id,repo=repo,revision=revision,url=f'https://huggingface.co/{repo}/resolve/{revision}/{name}'))
entry=dict(id='ltx',repo=sources[0][0],revision=sources[0][1],license='LTXV Open Weights 0.X; T5 dependency Apache-2.0',gated=False,task='optional distilled video',status='installation_pending_inference',files=files,size=sum(f['size'] for f in files))
path=ROOT/'models/manifest.json';manifest=json.loads(path.read_text())
manifest['models']=[m for m in manifest['models'] if m['id']!='ltx']+[entry]
path.write_text(json.dumps(manifest,indent=2));print(json.dumps(entry,indent=2))
