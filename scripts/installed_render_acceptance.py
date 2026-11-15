"""Exercise actual installed-model inference while the desktop editor is used."""
import copy,json,sys,time,uuid
from pathlib import Path
ENGINE=Path.home()/'AppData/Local/ORVYN Studio/engine'
WORK=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ENGINE))
from backend.core import get,save,write_json
from backend.pipeline import Pipeline
project=copy.deepcopy(get('projects','f37892ecf8044766b488a68db91eb84e'))
project['id']=uuid.uuid4().hex;project['title']='Installed runtime · concurrency test'
project['scenes']=project['scenes'][:3];project['music']=False
for shot in project['scenes']:
    shot['seed']+=40000;shot['selected_take']=None;shot['locked']=False
save('projects',project['id'],project)
pipeline=Pipeline();job=pipeline.launch(project,'render');last=''
receipt=WORK/'reports/installed-render-acceptance.json'
while True:
    job=get('jobs',job['id'])
    write_json(receipt,{'engine':str(ENGINE),'project':project['id'],'job':job,'actual_local_inference':True})
    if job['message']!=last:last=job['message'];print(last,flush=True)
    if job['state'] in ('completed','failed','cancelled'):break
    time.sleep(3)
pipeline.comfy.stop()
if job['state']!='completed':raise SystemExit(1)
