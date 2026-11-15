"""Real installed local inference for selected-scene commands."""
import json,sys,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path.home()/'AppData/Local/ORVYN Studio/engine';sys.path.insert(0,str(ENGINE))
from backend.studio_document import read,apply_operations
from backend.studio_ai import propose
document=read('documents','7902a09de8e04281b0e86a643d51b3e5')
selected=sorted(document['timeline']['tracks'][0]['clips'],key=lambda c:c['start'])[1]
cases=[('Make only this selected scene black and white. Keep the other scenes unchanged.','saturation',0),
       ('Add a 0.25 second fade in to this selected scene.','fade_in',6),
       ('Add the title A Small Wonder for the first two seconds of this scene.','title','A Small Wonder')]
results=[]
for prompt,field,expected in cases:
    started=time.time();result={'prompt':prompt,'passed':False}
    try:
        p=propose(document,{'prompt':prompt,'provider':'local','selected_clip':selected['id']},threading.Event(),lambda *a:None)
        ops=p['operations'];apply_operations(document,ops)
        if field=='title':ok=len(ops)==1 and ops[0]['type']=='add_clip' and ops[0]['clip']['text']==expected and ops[0]['clip']['start']==96 and ops[0]['clip']['duration']==48
        else:ok=len(ops)==1 and ops[0]['type']=='update_clip' and ops[0]['id']==selected['id'] and ops[0]['changes']=={field:expected}
        result.update(passed=ok,proposal=p['id'],operations=ops)
    except Exception as error:result['error']=str(error)
    result['seconds']=time.time()-started;results.append(result)
    (ROOT/'reports/scene-assistant-acceptance.json').write_text(json.dumps({'actual_local_inference':True,'project':document['id'],'base_revision':document['revision'],'cases':results},indent=2))
    print(prompt+': '+str(result['passed']),flush=True)
if not all(r['passed'] for r in results):raise SystemExit(1)
