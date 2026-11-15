"""Second and final corrective attempt for the rejected multi-panel blackout shot."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import get,save,write_json

id='f37892ecf8044766b488a68db91eb84e';project=get('projects',id)
write_json(ROOT/'reports/demo-before-final-correction.json',project)
shot=project['scenes'][2]
shot.update(prompt='One single continuous view of a quiet apartment during a midnight power cut. A wooden table and one tall rain-streaked window. The empty room is dark, lit only by faint blue moonlight. Deep navy city skyline outside. Wide composition, hand-painted animation background, full-bleed artwork.',
            motion='The room stays dark and still. A few raindrops slowly run down the window. Locked camera.',
            lighting='Very dim midnight blue ambient light. Unlit room. Dark night sky.',
            negative_prompt='comic panels, comic strip, storyboard sheet, split screen, collage, montage, multiple frames, white border, picture border, decorative frame, daylight, sunshine, white sky, letters, text, people',
            reference=None,reference_mode='keyframe',characters=[],location=None,seed=shot['seed']+100)
save('projects',id,project)
write_json(ROOT/'reports/demo-final-correction.json',{'round':2,'scene':'scene_3','finding':'First corrective take became a multi-panel comic strip.','change':'Use a single empty blackout-room establishing shot, without the human identity reference that carried panel framing.','status':'prepared; actual generation and review required'})
print('Prepared the final corrective shot. The active render remains immutable.')
