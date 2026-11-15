"""Verify the packaged engine without developer tools or the source Python on PATH."""
import json
import os
import subprocess
import sys
import argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--engine');parser.add_argument('--report',default='transfer-verification.json');args=parser.parse_args()
engine=Path(args.engine).resolve() if args.engine else ROOT/'exports/ORVYN-Transfer/engine'
env={**os.environ,'PATH':str(Path(os.environ['SystemRoot'])/'System32'),'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1',
     'ORVYN_DATA':str(engine/'data'),'ORVYN_MODELS':str(engine/'models/cache')}
report={'engine':str(engine),'checks':[]}
checks={'.venv':'import fastapi,sqlalchemy,psutil,win32crypt; from backend.core import ROOT; assert str(ROOT)==str(expected)',
        '.venv-comfy':'import torch,diffusers,transformers,cv2,accelerate; assert torch.version.cuda',
        '.venv-audio':'import torch,kokoro,faster_whisper,espeakng_loader; from pathlib import Path; assert Path(espeakng_loader.get_library_path()).is_relative_to(expected)',
        '.venv-qwen':'import torch,qwen_tts; assert torch.version.cuda'}
for name,imports in checks.items():
    code="import sys,shutil;from pathlib import Path;expected=Path.cwd();assert Path(sys.prefix).is_relative_to(expected);assert Path(sys.base_prefix).is_relative_to(expected);assert not any(shutil.which(x) for x in ('node','cargo','git'));"+imports+";print('runtime imports passed')"
    result=subprocess.run([engine/name/'Scripts/python.exe','-c',code],cwd=engine,env=env,capture_output=True,text=True,timeout=120,creationflags=0x08000000)
    report['checks'].append({'name':name,'passed':result.returncode==0,'output':(result.stdout+result.stderr)[-1200:]})
    print(name+': '+str(result.returncode),flush=True)
code="""
import threading
from backend.core import DATA,ROOT,ffmpeg
from backend.studio_media import run,import_media
from backend.studio_document import ProjectDocument,Clip,commit
from backend.studio_render import render
source=DATA/'transfer-fixture.mp4'
run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','color=teal:s=256x144:r=24:d=1','-c:v','libx264','-threads','2',source],DATA/'fixture.log')
cancel=threading.Event();report=lambda *a:None
asset=import_media(source,cancel,report)
doc=ProjectDocument(title='Fresh runtime test');doc.asset_ids=[asset['id']];doc.timeline.width=256;doc.timeline.height=144
doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=24)]
doc=commit(doc.model_dump());print(render(doc,DATA/'transfer-render',cancel,report))
"""
result=subprocess.run([engine/'.venv/Scripts/python.exe','-c',code],cwd=engine,env=env,capture_output=True,text=True,timeout=120,creationflags=0x08000000)
report['checks'].append({'name':'fresh_location_import_export','passed':result.returncode==0,'output':(result.stdout+result.stderr)[-1800:]})
report['status']='passed' if all(c['passed'] for c in report['checks']) else 'failed'
(ROOT/'reports'/args.report).write_text(json.dumps(report,indent=2))
print(report['status'],flush=True)
sys.exit(0 if report['status']=='passed' else 1)
