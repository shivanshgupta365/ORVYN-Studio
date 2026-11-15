"""Render the final reviewed corrections with real local models and preserved stage caches."""
import sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import get,write_json
from backend.pipeline import Pipeline
p=Pipeline();job=p.launch(get('projects','f37892ecf8044766b488a68db91eb84e'),'render')
write_json(ROOT/'reports/final-demo-job.json',{'job':job['id'],'generation':'actual local engines; completed unchanged stages reused','status':'running'})
message=''
while True:
    job=get('jobs',job['id'])
    if job['message']!=message:message=job['message'];print(message,flush=True)
    if job['state'] in ('completed','failed','cancelled'):
        write_json(ROOT/'reports/final-demo-job.json',job);print(job['state'],flush=True);break
    time.sleep(5)
if job['state']!='completed':raise SystemExit(1)
