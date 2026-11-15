"""Two reviewed motion replacements; preserve every previous take and exact workflow."""
import copy,json,shutil,sys,threading,time
from pathlib import Path
WORK=Path(__file__).resolve().parents[1]
ENGINE=Path.home()/'AppData/Local/ORVYN Studio/engine';sys.path.insert(0,str(ENGINE))
from backend.core import DATA,get,save,write_json
from backend.pipeline import Pipeline,snapshot_project,scene_key,store_frames
from backend.ltx import video
from backend import stage_cache
id='f37892ecf8044766b488a68db91eb84e';project=get('projects',id);before=snapshot_project(project)
write_json(WORK/'reports/demo-before-motion-review.json',project)
p=Pipeline();cancel=threading.Event();results=[]
for index,prompt in [(2,'A continuous locked wide shot of the dark blue apartment in the supplied image. The short dark-haired young man in his teal hoodie remains turned away, facing the rainy window. The camera stays behind him. Only raindrops slide down the glass. Nighttime hand-drawn anime. The room and person keep the exact same appearance throughout. No cuts.'),
                     (7,'A continuous wide exterior shot of the apartment buildings shown in the supplied image. Fine rain falls in front of the dark blue architecture. Small warm lights glow in the distant windows. The locked camera stays outside looking at the buildings for the entire shot. A hand-painted animated night cityscape. No cuts.')]:
    shot=project['scenes'][index];previous=DATA/'projects'/id/shot['id']/scene_key(before['scenes'][index],before)
    shot['motion']=prompt;shot['selected_take']=None;shot['locked']=False
    current=snapshot_project(project);folder=DATA/'projects'/id/shot['id']/scene_key(shot,current);folder.mkdir(parents=True,exist_ok=True)
    shutil.copy2(previous/'keyframe.png',folder/'keyframe.png')
    if (previous/'image-metrics.json').exists():shutil.copy2(previous/'image-metrics.json',folder/'image-metrics.json')
    print('Replacing actual motion for '+shot['id'],flush=True)
    frames,metrics=p.heavy('Reviewed background motion',video,p.comfy,shot,folder/'keyframe.png',project['aspect'],cancel,lambda message,*a:print(message,flush=True),style=project['style'],camera='locked',prompt_override=prompt)
    store_frames(frames,folder/'frames-ltx');write_json(folder/'video-ltx-metrics.json',metrics)
    stage_cache.publish(shot,current,folder);results.append({'scene':shot['id'],'folder':str(folder),'metrics':metrics})
save('projects',id,project)
job=p.launch(project,'render');last=''
while True:
    job=get('jobs',job['id'])
    if job['message']!=last:last=job['message'];print(last,flush=True)
    write_json(WORK/'reports/reviewed-motion-render.json',{'replacements':results,'job':job})
    if job['state'] in ('completed','failed','cancelled'):break
    time.sleep(3)
p.comfy.stop()
if job['state']!='completed':raise SystemExit(1)
