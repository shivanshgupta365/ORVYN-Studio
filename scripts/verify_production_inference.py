"""Actual local production extensions. Never substitute generated test patterns for AI."""
import json
import sys
import threading
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import DATA,MODELS,ffmpeg,write_json
from backend.pipeline import Pipeline
from backend.scheduler import lease
from backend.studio_media import run,probe

cancel=threading.Event();folder=DATA/'benchmarks/production-extensions';folder.mkdir(parents=True,exist_ok=True)
pipeline=Pipeline();report={};receipt=ROOT/'reports/production-extensions.json'
def save():write_json(receipt,report)
def step(name,fn):
    started=time.time()
    try:report[name]={'status':'inference_passed','result':fn(),'seconds':time.time()-started}
    except Exception as exc:report[name]={'status':'failed','error':str(exc),'seconds':time.time()-started}
    save();print(name+': '+report[name]['status'],flush=True)

def dialogue():
    target=folder/'dialogue';target.mkdir(exist_ok=True)
    pipeline.dialogue({'dialogue':[{'text':'The lights went out. Can you help?','voice':'af_heart'},
                                   {'text':'I can make a little light.','voice':'qwen_serena'}]},
                      {'language':'English','voice':'af_heart'},target)
    return json.loads((target/'voice.wav.json').read_text())

def portrait():
    import shutil
    target=folder/'human-portrait-photo.png'
    if not target.exists():
        source,metrics=pipeline.heavy('Lip sync portrait',pipeline.comfy.image,
            {'prompt':'Professional studio photograph, tightly framed frontal headshot of a fictional adult woman age 30, oval face, brown eyes, dark hair pulled back, neutral closed mouth, face centered filling the frame, symmetrical soft lighting, plain gray background, realistic skin texture, unobstructed face, looking directly at camera.','seed':3371},
            'Cinematic realism','1:1',cancel,lambda *a:None)
        shutil.copy2(source,target);write_json(target.with_suffix('.json'),metrics)
    return {'path':str(target)}

def lipsync():
    required=['musetalk','musetalk-vae','musetalk-whisper']
    if not all((MODELS/m/'verified.json').is_file() for m in required):raise ValueError('Verified MuseTalk components are missing')
    target=folder/'musetalk';target.mkdir(exist_ok=True)
    request={'models':str(MODELS),'image':str(folder/'human-portrait-photo.png'),'audio':str(folder/'dialogue/dialogue-0.wav'),
             'crop':[.15,.12,.85,.88],'output':str(target)}
    path=folder/'musetalk-request.json';write_json(path,request)
    with lease('editing','Experimental MuseTalk loading and sync test',cancel,min_ram_gb=4):
        run([ROOT/'.venv-comfy/Scripts/python.exe',ROOT/'scripts/musetalk_worker.py',path],folder/'musetalk.log',cancel)
    metrics=json.loads((target/'metrics.json').read_text())
    if abs(metrics['audio_seconds']-metrics['video_seconds'])>2/24:raise ValueError('Lip-sync frame/audio duration mismatch')
    if not metrics['mean_frame_difference']>0:raise ValueError('Lip-sync returned a static sequence')
    output=folder/'experimental-lipsync.mp4'
    run([ffmpeg(),'-y','-v','error','-framerate','24','-i',target/'%05d.png','-i',request['audio'],'-c:v','libx264','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-shortest',output],folder/'lipsync-encode.log',cancel)
    metrics.update(output=str(output),visual_sync_review='required; duration agreement is not perceptual synchronization')
    return metrics

step('multi_character_dialogue',dialogue)
step('human_portrait',portrait)
step('musetalk',lipsync)
if any(v['status']=='failed' for v in report.values()):sys.exit(1)
