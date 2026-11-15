"""Install verified SDXL reference conditioning and Hindi voice assets."""
import json
import os
from pathlib import Path
from huggingface_hub import HfApi
from download_models import install

ROOT=Path(__file__).resolve().parents[1]


def entry(id,repo,names,task):
    info=HfApi().model_info(repo,files_metadata=True)
    if info.gated or not info.card_data.get('license'):raise RuntimeError('License/access requires review')
    files={f.rfilename:f for f in info.siblings}
    selected=[n for n in files if names(n)] if callable(names) else names
    result=dict(id=id,repo=repo,revision=info.sha,license=info.card_data['license'],task=task,files=[])
    for name in selected:
        f=files[name]
        result['files'].append(dict(name=name,size=f.size,sha256=f.lfs.sha256 if f.lfs else None,git_blob=f.blob_id,url=f'https://huggingface.co/{repo}/resolve/{info.sha}/{name}'))
    result['size']=sum(f['size'] for f in result['files'])
    return result


def main():
    path=ROOT/'models/manifest.json';manifest=json.loads(path.read_text())
    additions=[entry('hindi-voices','hexgrad/Kokoro-82M',['voices/'+v+'.pt' for v in ('hf_alpha','hf_beta','hm_omega','hm_psi')],'Hindi and Hinglish speech'),
        entry('ip-adapter','h94/IP-Adapter',['sdxl_models/ip-adapter_sdxl_vit-h.safetensors','models/image_encoder/config.json','models/image_encoder/model.safetensors'],'SDXL character reference conditioning'),
        entry('sdxl-config','stabilityai/stable-diffusion-xl-base-1.0',lambda n:n.endswith(('.json','.txt')) and n.split('/')[0] in ('model_index.json','scheduler','text_encoder','text_encoder_2','tokenizer','tokenizer_2','unet','vae'),'Offline SDXL pipeline configuration')]
    for model in additions:
        manifest['models']=[m for m in manifest['models'] if m['id']!=model['id']]+[model]
    path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    os.environ['ORVYN_RANGE_DOWNLOAD']='1'
    for model in additions:install(model['id'])


if __name__=='__main__':main()
