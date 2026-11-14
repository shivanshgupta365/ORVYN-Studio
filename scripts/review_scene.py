"""Render an isolated real scene for visual diagnosis without editing the user's project."""
import json,sys,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.core import DATA,get,write_json
from backend.pipeline import Pipeline
request=json.loads(Path(sys.argv[1]).read_text())
project=get('projects',request['project'])
scene=next(s for s in project['scenes'] if s['id']==request['scene'])
scene={**scene,**request['changes']}
project={**project,'id':'review-'+uuid.uuid4().hex,'scenes':[scene],'music':False,'enhance':False,'mode':'cinema'}
folder=DATA/'projects'/project['id'];folder.mkdir(parents=True)
write_json(folder/'project.json',project)
pipeline=Pipeline();job=pipeline.launch(project,'render')
while True:
    result=get('jobs',job['id'])
    if result['state'] in ('completed','failed','cancelled'):
        print(json.dumps(result,indent=2));sys.exit(0 if result['state']=='completed' else 1)
    time.sleep(2)
