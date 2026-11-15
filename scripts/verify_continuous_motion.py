"""Two native-time shots for visual review, never a declaration of quality acceptance."""
import os,sys,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ['ORVYN_DATA']=str(Path.home()/'AppData/Local/ORVYN Studio/engine/data')
sys.path.insert(0,str(ROOT))
from backend.core import Project,Scene,save,get,write_json
from backend.pipeline import Pipeline
reference='projects/f37892ecf8044766b488a68db91eb84e/scene_9/ab9d6bc745e29b63/keyframe.png'
project=Project(title='Continuous motion · review pilot',script='A small dragon waves, then turns toward the window.',
    video_engine='ltx',mode='cinema',motion_timing='native',scenes=[
        Scene(id='wave',duration=5,seed=7614,reference=reference,prompt='A turquoise baby dragon with a cream belly sits on a wooden floor in a warm apartment.',
              motion='The dragon raises its right front paw, waves the paw from side to side twice, then puts it back on the floor. Its body stays seated. Locked camera, full body visible.'),
        Scene(id='turn',duration=5,seed=7615,continuity='continue',prompt='The same turquoise baby dragon with a cream belly sits in the same apartment.',
              motion='The seated dragon slowly turns its head and shoulders toward the glowing window behind it, looking over its shoulder. Its tail swings gently across the floor. Locked camera, full body visible.')
    ]).model_dump()
project['id']=uuid.uuid4().hex
save('projects',project['id'],project)
pipeline=Pipeline();job=pipeline.launch(project)
last=''
while True:
    job=get('jobs',job['id'])
    write_json(ROOT/'reports/continuous-motion-pilot.json',{'project':project['id'],'job':job,'visual_acceptance':'pending'})
    if job['message']!=last:last=job['message'];print(last,flush=True)
    if job['state'] in ('completed','failed','cancelled'):break
    time.sleep(3)
pipeline.comfy.stop()
if job['state']!='completed':raise SystemExit(1)
