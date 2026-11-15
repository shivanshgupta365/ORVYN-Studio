"""Prepare a desktop-created project; reuse only byte-verified, matching AI takes."""
import os,sys,copy,hashlib,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ['ORVYN_DATA']=str(Path.home()/'AppData/Local/ORVYN Studio/engine/data')
sys.path.insert(0,str(ROOT))
from backend.core import DATA,Scene,Project,get,save,read_json,write_json
from backend.pipeline import snapshot_project,continuation_context,scene_key,video_checkpoint
from backend import stage_cache

parser=argparse.ArgumentParser();parser.add_argument('--shots',type=int,default=3);args=parser.parse_args()
id='b01a2e2c615f4bb28b1c644d938a15e1'
p=get('projects',id)
assert p and p['title']=='A Window of His Own'
pilot=get('projects','966920bb6664438cb678e0d3faba50fd')
scenes=copy.deepcopy(pilot['scenes'])
scenes[0]['narration']='He said hello without saying a word.'
scenes[1]['narration']='Then the whole wide world caught his eye.'
beats=[
 ('approach','The same turquoise baby dragon faces the window in the same warm apartment.',
  'The dragon takes two small steps forward toward the window, moving away from the camera. Its tail follows naturally. It stops beside the window. Locked camera.',
  'Beyond the glass, a thousand windows glowed.'),
 ('descent','Rear view of the same turquoise baby dragon clinging to the wooden apartment window frame.',
  'The dragon carefully climbs down the wooden frame. Its hind feet step onto the horizontal wooden ledge below. It releases its front paws and stands on the ledge, still facing the window. Locked camera. Keep its head facing away from the camera throughout.',
  'Every great climb needs a careful way down.'),
 ('settle','Rear view of the same turquoise baby dragon standing on the broad wooden window ledge.',
  'The dragon bends its hind legs and sits down on the broad wooden ledge. Its long tail slowly curls around its feet. It keeps looking out of the window. Locked camera.',
  'There was still a whole wide world to discover.'),
 ('listen','Front view of the same turquoise baby dragon sitting on the wooden window ledge.',
  'The seated dragon tilts its head slightly to its right, listening, then returns it upright. Its ears twitch once. Its body stays seated and the paws stay planted. Locked camera, preserve the full body and original proportions.',
  'Outside, the city whispered goodnight.'),
 ('goodnight','Front view of the same turquoise baby dragon sitting on the wooden window ledge.',
  'The dragon lifts its right front paw and waves gently twice toward the viewer, then lowers the paw back onto the wooden ledge. Its body stays seated. Locked camera, preserve the full body and original proportions.',
  'He answered with one last wave.'),
 ('rest','Front view of the same turquoise baby dragon sitting in the warm apartment window.',
  'The seated dragon slowly lowers its head a little and closes its eyes. Its chest rises and falls with a gentle breath. Its paws remain planted. Locked camera, preserve its size and the window.',
  'For the first time, the room felt like home.'),
 ('sleep','The same turquoise baby dragon rests peacefully at the warm apartment window.',
  'The dragon keeps its eyes closed, its chest gently rises and falls with slow breathing. One ear softly twitches and settles. Its head remains lowered and its body stays in the same resting pose. Locked camera.',
  'Tomorrow, perhaps. Tonight, he belonged.')]
for i,(sid,prompt,movement,narration) in enumerate(beats):
 scenes.append(Scene(id=sid,prompt=prompt,motion=movement,narration=narration,duration=5,seed=8110+i,continuity='continue',video_engine='ltx').model_dump())
existing={s['id']:s for s in p['scenes']}
scenes=[existing.get(s['id'],s) for s in scenes]
plan={**p,'scenes':scenes,'music':True,'enhance':False,'video_engine':'ltx','motion_timing':'native','mode':'cinema'}
Project.model_validate({k:v for k,v in plan.items() if k in Project.model_fields})
write_json(ROOT/'reports/continuous-film-plan.json',{'project':id,'target_seconds':45,'plan':plan,'status':'shot-by-shot generation and review in progress'})
p={**plan,'scenes':scenes[:args.shots]};save('projects',id,p)
frozen=snapshot_project(p)
old_quality=read_json(DATA/'projects'/pilot['id']/'latest-export.json')['quality']
reused=[];previous=None
for index in range(2):
 shot=scenes[index];context=continuation_context(shot,frozen,previous)
 source=Path(old_quality['scenes'][index]['source'])
 engine='ltx' if index==0 else 'wan22'
 meta=read_json(source/'take.json')
 assert all(meta['scene'][k]==shot[k] for k in ('prompt','motion','seed','duration','reference','continuity'))
 metrics=video_checkpoint(source/f'video-{engine}-metrics.json',source/f'frames-{engine}')
 assert metrics and metrics['source_frames']==121 and metrics.get('source_fps')==24
 if index:
  assert hashlib.sha256((source/'keyframe.png').read_bytes()).hexdigest()==context['_continuity_keys'][shot['id']]
 stage_cache.publish(shot,context,source)
 reused.append({'scene':shot['id'],'source':str(source),'engine':engine,'source_frames':121,'reason':'identical visual direction, seed, duration and starting image; new narration is separate inference'})
 previous=(shot,context)
write_json(ROOT/'reports/continuous-film-reused-takes.json',reused)
print(id,flush=True)
