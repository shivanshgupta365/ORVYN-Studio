"""Stage-specific dependencies preserve costly inference when only editing text/timing."""
import hashlib
import json
from pathlib import Path
from filelock import FileLock
from .core import DATA, MODELS, safe_path, write_json
from .styles import VERSION


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()[:24]


def keys(scene,project):
    from .studio_document import read
    continuity=[]
    for id in scene.get('characters',[])+([scene['location']] if scene.get('location') else [])+[line['character'] for line in scene.get('dialogue',[]) if line.get('character')]:
        item=project.get('_library',{}).get(id) or read('library',id)
        continuity.append(item)
        for ref in item.get('references',[]):
            continuity.append((project.get('_reference_assets',{}).get(ref) or read('assets',ref))['sha256'])
    def revision(model):
        receipt=MODELS/model/'verified.json'
        return json.loads(receipt.read_text()).get('revision') if receipt.exists() else None
    reference=scene.get('reference')
    if reference:
        file=safe_path(reference)
        reference=hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else reference
    visual_continuity=[{k:v for k,v in item.items() if k!='voice'} if isinstance(item,dict) else item for item in continuity]
    speech_continuity=[{k:item.get(k) for k in ('id','voice')} for item in continuity if isinstance(item,dict)]
    image=digest([scene['prompt'],scene.get('seed'),reference,scene.get('reference_mode','keyframe'),scene.get('reference_strength',.65),project['style'],project['aspect'],project.get('camera_preset','auto'),VERSION,revision('sdxl'),visual_continuity])
    if scene.get('lighting') or scene.get('negative_prompt'):image=digest([image,scene.get('lighting',''),scene.get('negative_prompt','')])
    if scene.get('continuity')=='continue':image=digest([image,project.get('_continuity_keys',{}).get(scene['id'])])
    video=digest([image,scene.get('motion'),scene.get('video_engine','project'),project.get('video_engine','wan22'),revision('wan22'),revision('ltx')])
    if scene.get('motion_seed') is not None:video=digest([video,'motion-seed',scene['motion_seed']])
    if project.get('motion_timing')=='native':
        from .motion import VERSION as MOTION_VERSION
        video=digest([video,'native',MOTION_VERSION,scene['duration']])
    voice=scene.get('voice') or project.get('voice','af_heart')
    if scene.get('characters') and not scene.get('voice'):voice=(project.get('_library',{}).get(scene['characters'][0]) or read('library',scene['characters'][0])).get('voice') or voice
    speech=digest([scene.get('narration',''),voice,project.get('language','English'),scene.get('dialogue',[]),speech_continuity,revision('qwen'),revision('kokoro')])
    return {'image':image,'video':video,'speech':speech}


def index_path(project):return DATA/'projects'/project['id']/'stage-cache.json'


def load(project):
    path=index_path(project)
    return json.loads(path.read_text()) if path.exists() else {'image':{},'video':{},'speech':{}}


def publish(scene,project,folder):
    stage=keys(scene,project)
    with FileLock(str(index_path(project))+'.lock'):
        cache=load(project)
        if (folder/'keyframe.png').is_file():cache['image'][stage['image']]=str(folder.relative_to(DATA))
        if any(folder.glob('video-*-metrics.json')):cache['video'][stage['video']]=str(folder.relative_to(DATA))
        if (folder/'voice.wav').is_file():cache['speech'][stage['speech']]=str(folder.relative_to(DATA))
        write_json(index_path(project),cache)


def restore(scene,project,folder,stages=('image','video','speech')):
    import shutil
    cache=load(project);stage=keys(scene,project)
    for kind,patterns in [('image',['keyframe.png','image-metrics.json']),('video',['frames-*','video-*-metrics.json']),('speech',['voice.wav','voice.wav.json','transcript.json'])]:
        if kind not in stages:continue
        old=cache[kind].get(stage[kind])
        if not old:continue
        source=safe_path(old)
        if source==folder:continue
        for pattern in patterns:
            for file in source.glob(pattern):
                target=folder/file.name
                if target.exists():continue
                if file.is_dir():shutil.copytree(file,target)
                else:shutil.copy2(file,target)
