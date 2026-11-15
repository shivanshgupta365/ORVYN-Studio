"""Art-direct the existing, desktop-created acceptance project; never fake inference."""
import copy
import sys
import threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import DATA,Project,Scene,get,save,write_json
from backend.studio_document import put,uid
from backend.studio_media import import_media

id='f37892ecf8044766b488a68db91eb84e'
project=get('projects',id)
if not project or project['title']!='The Smallest Light':raise ValueError('Expected the desktop-created acceptance film')
write_json(DATA/'projects'/id/'desktop-created-original.json',copy.deepcopy(project))
reference=DATA/'benchmarks/ip-adapter/production-test/output.png'
asset=import_media(reference,threading.Event(),lambda *a:None,{'kind':'local_sdxl_ip_adapter','benchmark':'ip-adapter/production-test'})
dragon=put('library',{'id':'demo-ember','kind':'character','name':'Ember','description':'A tiny turquoise baby dragon with huge amber eyes, a pale cream belly, two small curved gold horns, tiny folded wings and rounded paws.','wardrobe':'No clothing or accessories.','continuity':'Childlike proportions. Palm-sized beside the human. Warm friendly expression.','voice':'af_heart','references':[asset['id']]})
world=put('library',{'id':'demo-apartment','kind':'location','name':'Rainy apartment','description':'A modest cozy apartment at night, wooden table, rain-streaked window, amber paper lantern, distant city rooftops in deep blue.','wardrobe':'','continuity':'Teal shadows, warm amber practical light. Rain remains outside.','voice':'af_heart','references':[]})
shots=[
('Wide cinematic establishing shot inside a cozy apartment at night. A young adult man with short dark hair wearing a plain teal hoodie stands beside a rain-streaked window. Wooden table and unlit paper lantern in foreground. City lights beyond the window. Hand-painted fantasy anime, cool blue storm light, full scene without a picture frame.',
 'Rain slides down the window. The young man slowly looks toward the wooden table. Slow subtle camera push in.',
 'The storm arrived before I did.',False),
('Medium shot of Ember, a tiny turquoise baby dragon with large amber eyes, pale cream belly and small gold horns, sitting on a wooden apartment table beside an unlit cream paper lantern. A rain-streaked window behind him. Full scene, open composition, no decorative frame.',
 'The baby dragon blinks and gently turns toward the rain. Its tiny chest rises with a calm breath. Locked camera.',
 'But someone small was waiting at home.',True),
('Wide shot of a dark apartment during a power cut, a rain-streaked window glowing deep blue. A small turquoise dragon silhouette sits on the wooden table beside an unlit paper lantern. The young man in a teal hoodie stands nearby in silhouette. Cinematic blue darkness, readable silhouettes, no frame.',
 'Rain moves on the glass. The dragon cautiously lifts its head in the darkness. Subtle slow camera drift.',
 'Then every light in the building went out.',False),
('Close shot of the face and little front paws of a turquoise baby dragon, amber eyes, cream belly, small gold horns. A tiny amber spark glows near its mouth, illuminating its curious expression. Dark blue apartment background, cinematic closeup, no frame.',
 'A single tiny warm spark flickers near the dragon mouth. The dragon blinks with a surprised gentle expression. Locked camera.',
 'Ember had one little light left.',True),
('Close detail shot: human hands in plain teal hoodie sleeves carefully place a small unlit cream paper lantern on a wooden table. The turquoise baby dragon is visible at the side looking toward it. Dim blue apartment, cinematic composition, natural hands, no frame.',
 'The paper lantern rocks gently as the hands settle beside it. The baby dragon leans forward slightly. Slow push in.',
 'I brought the lantern closer.',False),
('Medium close shot of a turquoise baby dragon with amber eyes, cream belly and small gold horns beside a softly glowing amber paper lantern on a wooden table. Warm light illuminates the dragon face. Dark rainy apartment behind, no decorative frame.',
 'The amber lantern light grows softly brighter. The dragon relaxes and blinks. Very gentle natural movement.',
 'One careful breath was all it took.',True),
('Medium shot at a rain-streaked apartment window. A young man with short dark hair wearing a plain teal hoodie holds a glowing amber paper lantern at chest height. A tiny turquoise baby dragon rests on the nearby windowsill. Deep blue rainy city beyond. Hand-painted anime, no frame.',
 'The man holds the glowing lantern steady. Its light flickers softly against the rain. Gentle cloth movement. Slow camera push.',
 'We set our little sun by the window.',False),
('Cinematic wide exterior of rainy city apartment buildings at night, deep midnight blue, one bright amber paper lantern visible in a window and several small warm windows in the building across the narrow street. Hand-painted anime background art, atmospheric rain, no people closeup, no frame.',
 'Fine rain falls slowly past the buildings. Warm window lights shimmer gently in the wet glass. Locked camera.',
 'Across the street, another light answered.',False),
('Intimate medium close shot of a tiny turquoise baby dragon with huge amber eyes, pale cream belly and small gold horns curled beside a glowing amber paper lantern on a wooden table. A young man in a teal hoodie sits softly out of focus behind him. Cozy apartment, warm peaceful amber light, full scene without border.',
 'The sleepy baby dragon lowers its head slightly and blinks slowly. The lantern flickers gently. A calm subtle push in.',
 'Sometimes the smallest light makes a home.',True),
]
scenes=[]
for index,(prompt,motion,narration,conditioned) in enumerate(shots):
    scene=Scene(id=f'scene_{index+1}',prompt=prompt,motion=motion,narration=narration,duration=5,seed=5610+index,
                video_engine='ltx',characters=[dragon['id']] if conditioned else [],location=world['id'],
                reference_mode='identity' if conditioned else 'keyframe',reference_strength=.40)
    scenes.append(scene.model_dump())
project.update(scenes=scenes,video_engine='ltx',mode='cinema',music=True,enhance=False,aspect='9:16',voice='af_heart')
Project.model_validate({k:v for k,v in project.items() if k in Project.model_fields})
save('projects',id,project)
write_json(ROOT/'reports/demo-art-direction.json',{'project':id,'target_seconds':45,'shots':scenes,'character':dragon,'world':world,'status':'prepared; actual generation and review required'})
print(id,flush=True)
