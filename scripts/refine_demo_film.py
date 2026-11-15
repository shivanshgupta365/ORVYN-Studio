"""First corrective pass after inspecting actual generated keyframes."""
import copy
import sys
import threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import DATA,get,save,write_json
from backend.studio_document import read,put
from backend.studio_media import import_media

id='f37892ecf8044766b488a68db91eb84e';project=get('projects',id)
write_json(ROOT/'reports/demo-before-correction.json',copy.deepcopy(project))
best=DATA/'projects'/id/'scene_2/ee824af99006ad21/keyframe.png'
asset=import_media(best,threading.Event(),lambda *a:None,{'kind':'local_ai_character_reference','source_film':id,'source_scene':'scene_2'})
character=read('library',project['scenes'][1]['characters'][0]);character['references']=[asset['id']]
character['description']='Small turquoise baby dragon, amber almond eyes, pale cream segmented belly, three short gold forehead horns, gold cheek spikes, small folded wings.'
put('library',character)
night='Night interior, very dim deep blue ambient light, dark navy window glass, heavy shadows, no daylight, only a faint blue rim on the subject.'
warm='Night interior, one small amber lantern as the only light source, deep navy shadows, dark blue window glass, warm face against a dark background.'
exclude='daylight, daytime, sunshine, white sky, decorative frame, ornate border, picture border, text, candle, lamp post'
for number in (2,3,4,5,6,7,9):
    s=project['scenes'][number-1];s['lighting']=night if number in (2,3,5) else warm
    s['negative_prompt']=exclude;s['seed']+=100
    if s.get('characters'):s['reference_strength']=.7
project['scenes'][2]['prompt']='Dark apartment during a power cut at midnight. Silhouette of a young man in a teal hoodie beside a dark rain-streaked window. Unlit room, cold blue shadows, almost black outside. Medium wide shot, hand-painted anime.'
project['scenes'][4]['prompt']='Close detail of one small round paper lantern sitting unlit on a wooden tabletop in a dark apartment at midnight. A human hand gently slides the lantern across the table. The lantern has amber paper sides and a dark wood base. Background almost black, hand-painted anime.'
project['scenes'][5]['prompt']='Small turquoise baby dragon with amber eyes, cream belly and gold horns beside a round paper lantern on a wooden table. A tiny orange flame leaves the dragon mouth toward the lantern. The lantern begins glowing amber. Nighttime apartment, dark blue window, medium close shot, hand-painted anime.'
project['scenes'][5]['motion']='The small dragon breathes one gentle short orange flame toward the lantern. The paper lantern glows warmly. The dragon remains in place. Locked camera.'
project['scenes'][5]['video_engine']='wan22'
project['scenes'][6]['prompt']='Young adult man with short dark hair and plain teal hoodie holding one glowing round amber paper lantern at chest height beside a rain-streaked window at midnight. Outside is a dark blue city with only a few distant lights. Side view, hand-painted anime.'
save('projects',id,project)
write_json(ROOT/'reports/demo-correction-review.json',{'round':1,'project':id,'changed_shots':[2,3,4,5,6,7,9],
    'findings':['Initial shots 2/3/7 read as daylight despite a night story','Shot 5 dragon scale and face differed','Shot 6 acquired an ornate picture border','First-pass lantern design varied'],
    'changes':['Use the actual scene-2 dragon as identity reference','Override conflicting preset lighting per shot','Add negative constraints for daylight and picture borders','Use Wan for the story action in shot 6'],
    'status':'prepared; generation and review required'})
print('Corrective takes prepared; existing render snapshot remains unchanged.',flush=True)
