"""Observe a real installed-app session. Duration alone never establishes acceptance."""
import json
import sqlite3
import subprocess
import time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1]
started=time.time();samples=[];output=ROOT/'reports/mixed-session.json'
while time.time()-started<3600:
    sample={'elapsed':round(time.time()-started,2),'ram_used_gb':round(psutil.virtual_memory().used/1024**3,3),'ram_available_gb':round(psutil.virtual_memory().available/1024**3,3)}
    try:
        gpu=subprocess.run(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,creationflags=0x08000000)
        sample['gpu']=gpu.stdout.strip()
        connection=sqlite3.connect(ROOT/'data/orvyn.db',timeout=2)
        sample['projects']=[{'id':p['id'],'revision':p['revision']} for (body,) in connection.execute('select body from studio_documents') for p in [json.loads(body)]]
        sample['jobs']=[{'id':p['id'],'state':p['state'],'action':p['action'],'progress':p.get('progress',0)} for (body,) in connection.execute('select body from jobs where updated>?',(started,)) for p in [json.loads(body)]]
        sample['app_running']=any(p.info['name']=='orvyn-studio.exe' for p in psutil.process_iter(['name']))
        connection.close()
    except Exception as exc:sample['error']=str(exc)
    samples.append(sample)
    output.write_text(json.dumps({'started':started,'elapsed':time.time()-started,'required_seconds':3600,'status':'observing','samples':samples},indent=2))
    time.sleep(10)
output.write_text(json.dumps({'started':started,'elapsed':time.time()-started,'required_seconds':3600,'status':'observation_complete_review_required','samples':samples},indent=2))
print('One-hour observation complete; review actual job and editing activity before acceptance.',flush=True)
