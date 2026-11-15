"""Install the core MuseTalk inference assets, without unneeded training/UI dependencies."""
import json
import os
from pathlib import Path
from install_continuity import entry
from download_models import install
ROOT=Path(__file__).resolve().parents[1]


def main():
    additions=[entry('musetalk','TMElyralab/MuseTalk',['musetalkV15/musetalk.json','musetalkV15/unet.pth'],'Experimental human-face lip synchronization'),
               entry('musetalk-vae','stabilityai/sd-vae-ft-mse',['config.json','diffusion_pytorch_model.safetensors'],'MuseTalk image encoder'),
               entry('musetalk-whisper','openai/whisper-tiny',['config.json','model.safetensors','preprocessor_config.json'],'MuseTalk speech features')]
    path=ROOT/'models/manifest.json';manifest=json.loads(path.read_text())
    for model in additions:manifest['models']=[m for m in manifest['models'] if m['id']!=model['id']]+[model]
    path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    os.environ['ORVYN_RANGE_DOWNLOAD']='1'
    for model in additions:install(model['id'])


if __name__=='__main__':main()
