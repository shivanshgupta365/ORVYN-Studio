"""Pin the official ComfyUI ACE-Step 1.5 split workflow's exact dependencies."""
import json
from pathlib import Path
from huggingface_hub import HfApi, hf_hub_download
ROOT=Path(__file__).resolve().parents[1]
repo='Comfy-Org/ACE-Step-1.5'
revision='371bb1680f8c88d8c1083f6ffb6330d3d55bff76'
names=['split_files/diffusion_models/acestep_v1.5_turbo.safetensors','split_files/text_encoders/qwen_0.6b_ace15.safetensors','split_files/text_encoders/qwen_1.7b_ace15.safetensors','split_files/vae/ace_1.5_vae.safetensors']
info=HfApi().model_info(repo,revision=revision,files_metadata=True)
if info.gated:raise RuntimeError('Gated access requires user action')
files=[]
for name in names:
    f=next(f for f in info.siblings if f.rfilename==name)
    if not f.lfs:raise RuntimeError('Missing published LFS digest')
    files.append(dict(name=name,size=f.size,sha256=f.lfs.sha256,git_blob=f.blob_id,url=f'https://huggingface.co/{repo}/resolve/{revision}/{name}'))
entry=dict(id='ace',repo=repo,revision=revision,license='Apache-2.0 (Comfy repack); original ACE-Step MIT',gated=False,task='optional music generation',status='installation_pending_inference',files=files,size=sum(f['size'] for f in files))
path=ROOT/'models/manifest.json';manifest=json.loads(path.read_text());manifest['models']=[m for m in manifest['models'] if m['id']!='ace']+[entry];path.write_text(json.dumps(manifest,indent=2))
for source,target in [('README.md','ace-comfy-README.md'),('LICENSE','ace-comfy-LICENSE.txt')]:
    if any(f.rfilename==source for f in info.siblings):
        local=hf_hub_download(repo,source,revision=revision)
        (ROOT/'docs/model-sources'/target).write_bytes(Path(local).read_bytes())
print(json.dumps(entry,indent=2))
