"""Real local-model command benchmark; uses fixtures for edit semantics, not fake media inference."""
import json
import os
import sys
import threading
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['ORVYN_DATA']=str(ROOT/'data/editor-benchmark')
from backend.studio_document import ProjectDocument,Clip,Asset,put,apply_operations
from backend.studio_ai import local_server,IntentPlan,intent_operations,EDITOR_INSTRUCTION,sharing_preview
from backend.scheduler import lease
import requests


def main():
    asset=Asset(id='benchmark-source',name='Dialogue source',original_name='fixture.mp4',path='fixture.mp4',sha256='0'*64,size=1,kind='video',duration=60,has_audio=True,
        transcript=[{'start':0,'end':3,'text':'Welcome to our film.'}],provenance={'kind':'command_validation_fixture','silences':[[3,4]]})
    put('assets',asset.model_dump())
    doc=ProjectDocument(title='Command validation');doc.asset_ids=[asset.id]
    doc.timeline.tracks[0].clips=[Clip(id='picture',asset_id=asset.id,name='Opening shot',duration=480)]
    doc.timeline.tracks[2].clips=[Clip(id='music-bed',asset_id=asset.id,name='Music bed',duration=480,volume=.5)]
    document=doc.model_dump();clips=[{'track':t['kind'],**c} for t in document['timeline']['tracks'] for c in t['clips']]
    cases=[]
    for value in (0,.1,.25,.5,.75,1):cases.append((f'Set the selected clip volume to {value}.','set_volume',value,'picture'))
    for value in (.25,.5,1,1.5,2,4):cases.append((f'Play the selected clip at {value}x speed.','set_speed',value,'picture'))
    for value in ('9:16','16:9','1:1'):cases.append((f'Change the canvas to {value}.','set_aspect',value,None))
    for value in (-.2,0,.1,.3):cases.append((f'Set selected clip brightness to {value}.','brightness',value,'picture'))
    for value in (.5,1,1.2):cases.append((f'Set selected clip contrast to {value}.','contrast',value,'picture'))
    for value in (0,.7,1.5):cases.append((f'Set selected clip saturation to {value}.','saturation',value,'picture'))
    for type in ('fade_in','fade_out'):
        for value in (.5,1):cases.append((f'Add a {value} second {type.replace("_"," ")} to the selected clip.',type,value,'picture'))
    cases += [('Mute the selected clip.','set_volume',0,'picture'),('Turn the music down to 20 percent.','set_volume',.2,'music-bed'),
              ('Double the playback speed of the selected clip.','set_speed',2,'picture'),
              ('Make the video vertical, 9:16.','set_aspect','9:16',None),('Make the video square.','set_aspect','1:1',None),
              ('Add subtitles from the selected clip speech.','add_captions',None,'picture'),
              ('Duck music under dialogue.','duck_music',None,None),
              ('Remove long silent pauses from the selected clip.','remove_silence',None,'picture'),
              ('Keep seconds 2 through 8 of the selected clip.','trim',(2,8),'picture'),
              ('Split the selected clip at 5 seconds.','split',5,'picture'),
              ('Add a title reading The Beginning for the first three seconds.','add_title','The Beginning',None)]
    assert len(cases)==40
    output=ROOT/'reports/editor-command-benchmark.json';results=[];cancel=threading.Event()
    with lease('editing','40-command local assistant acceptance',cancel,min_ram_gb=3):
        with local_server(cancel) as (url,token):
            for n,(prompt,expected,value,target) in enumerate(cases):
                started=time.time();record={'prompt':prompt,'expected':expected,'passed':False,'schema_valid':False}
                try:
                    response=requests.post(url+'/v1/chat/completions',headers={'Authorization':'Bearer '+token},json={
                        'model':'local','messages':[{'role':'system','content':EDITOR_INSTRUCTION},{'role':'user','content':json.dumps(sharing_preview(document,{'prompt':prompt,'selected_clip':'picture'})['payload'])}],
                        'temperature':0,'max_tokens':600,'response_format':{'type':'json_schema','json_schema':{'name':'edit_plan','schema':IntentPlan.model_json_schema()}}},timeout=180)
                    response.raise_for_status();record['raw']=response.json()['choices'][0];plan=IntentPlan.model_validate_json(record['raw']['message']['content'])
                    ops=intent_operations(document,plan);apply_operations(document,ops);record['schema_valid']=True
                    action=plan.actions[0];correct=len(plan.actions)==1 and action.type==expected and (target is None or action.clip_id==target)
                    if isinstance(value,str):correct=correct and action.text.lower()==value.lower()
                    elif isinstance(value,tuple):correct=correct and (action.start,action.end)==value
                    elif value is not None:correct=correct and abs((action.start if expected=='split' else action.value)-value)<.001
                    record.update(passed=correct,plan=plan.model_dump(),operations=ops)
                except Exception as exc:record['error']=str(exc)
                record['seconds']=round(time.time()-started,3);results.append(record)
                report={'model':'Qwen3-VL-2B-Instruct-Q4_K_M','runtime':'llama.cpp CPU','real_inference':True,'completed':len(results),'required':40,'passed':sum(r['passed'] for r in results),'schema_valid':sum(r['schema_valid'] for r in results),'cases':results}
                output.write_text(json.dumps(report,indent=2),encoding='utf-8')
                print(f'{n+1}/40 {"PASS" if record["passed"] else "FAIL"} {prompt} ({record["seconds"]}s)',flush=True)
    if sum(r['passed'] for r in results)<36 or not all(r['schema_valid'] for r in results):sys.exit(1)


if __name__=='__main__':main()
