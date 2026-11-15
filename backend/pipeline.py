import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
import uuid
import os
import copy
import psutil
from filelock import FileLock,Timeout
from pathlib import Path
from .core import ROOT, DATA, MODELS, save, get, records, ffmpeg, safe_path, require_resources, write_json, read_json
from .comfy import Comfy
from .styles import VERSION
from .ltx import video as ltx_video
from .music import generate as generate_music
from .audio_filters import normalize
from .scheduler import cpu_lease, lease
from . import stage_cache
from . import motion

def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()[:16]

def visual_scene(scene):
    return {k:v for k,v in scene.items() if k not in ('narration','dialogue','voice','locked')
            and (k!='motion_seed' or v is not None)}
def scene_key(scene,project):
    if scene.get('selected_take'):return scene['selected_take']
    defaults={'voice':None,'characters':[],'location':None,'reference_mode':'keyframe','reference_strength':.65,'dialogue':[],'lighting':'','negative_prompt':'','continuity':'cut','motion_seed':None}
    values=[{k:v for k,v in scene.items() if k not in ('video_engine','selected_take') and not (k in defaults and defaults[k]==v)},project['style'],project['aspect'],project.get('camera_preset','auto'),project.get('voice','af_heart'),VERSION]
    ids=scene.get('characters',[])+([scene['location']] if scene.get('location') else [])+[line['character'] for line in scene.get('dialogue',[]) if line.get('character')]
    if project.get('_library') and ids:values.append({id:project['_library'][id] for id in ids})
    if project.get('motion_timing')=='native':values.append(['native',motion.VERSION,scene_engine(scene,project)])
    if scene.get('continuity')=='continue':values.append(project.get('_continuity_keys',{}).get(scene['id']))
    return fingerprint(values)


def snapshot_project(project):
    from .studio_document import read
    project=copy.deepcopy(project)
    if '_library' not in project:
        ids={id for s in project['scenes'] for id in s.get('characters',[])+([s['location']] if s.get('location') else [])+[line['character'] for line in s.get('dialogue',[]) if line.get('character')]}
        project['_library']={id:read('library',id) for id in ids}
        project['_reference_assets']={ref:read('assets',ref) for item in project['_library'].values() for ref in item.get('references',[])}
    if '_takes' not in project:
        project['_takes']={}
        for scene in project['scenes']:
            if scene.get('locked') and not scene.get('selected_take'):
                raise ValueError('Select a saved take before locking this shot.')
            if scene.get('selected_take'):
                take=DATA/'projects'/project['id']/scene['id']/scene['selected_take']/'take.json'
                if not take.is_file():raise ValueError('Selected take is missing. Restore its files or choose another take.')
                project['_takes'][scene['id']]=read_json(take)
    if '_continuity_keys' not in project:
        project['_continuity_keys']={};previous=None
        for shot in project['scenes']:
            if previous is not None and shot.get('continuity')=='continue':
                library={k:{a:b for a,b in v.items() if a!='voice'} for k,v in project.get('_library',{}).items()}
                project['_continuity_keys'][shot['id']]=fingerprint([visual_scene(previous),project['_continuity_keys'].get(previous['id']),library,project['style'],project['aspect']])
            previous=shot
    return project


def take_context(scene,project):
    metadata=project.get('_takes',{}).get(scene['id'])
    if not metadata:return scene,project
    frozen={**project,**{k:metadata[k] for k in ('style','aspect','voice','language','mode','motion_timing') if k in metadata},
            'camera_preset':metadata.get('camera',project.get('camera_preset','auto')),
            '_library':metadata.get('library',{}),'_reference_assets':metadata.get('reference_assets',{})}
    shot={**metadata['scene'],'selected_take':scene['selected_take'],'locked':scene.get('locked',False)}
    if metadata.get('engine'):shot['video_engine']=metadata['engine']
    return shot,frozen

def continuation_context(scene,project,parent):
    """Bind continuation caches to the actual generated image, not speech or filenames."""
    if scene.get('continuity')!='continue' or parent is None:return project
    prior,context=parent
    engine=scene_engine(prior,context)
    folder=DATA/'projects'/project['id']/prior['id']/scene_key(prior,context)
    if video_checkpoint(folder/f'video-{engine}-metrics.json',folder/f'frames-{engine}') is None and not prior.get('selected_take'):
        cached=stage_cache.load(project)['video'].get(stage_cache.keys(prior,context)['video'])
        if cached:folder=safe_path(cached)
    if video_checkpoint(folder/f'video-{engine}-metrics.json',folder/f'frames-{engine}') is None:
        if project.get('mode')!='storyboard':
            raise ValueError('Generate and review the preceding shot before continuing its action.')
        # Planning must not require expensive video generation. Reference-conditioned
        # storyboard images have distinct cache keys and never stand in for motion.
        image_folder=DATA/'projects'/project['id']/prior['id']/scene_key(prior,context)
        if not (image_folder/'keyframe.png').is_file():
            cached=stage_cache.load(project)['image'].get(stage_cache.keys(prior,context)['image'])
            if cached:image_folder=safe_path(cached)
        source=image_folder/'keyframe.png'
        if not source.is_file():raise ValueError('Create the preceding storyboard keyframe first.')
        checksum=hashlib.sha256(source.read_bytes()).hexdigest()
        return {**project,'_continuity_keys':{**project.get('_continuity_keys',{}),scene['id']:fingerprint(['storyboard-reference',checksum])},
                '_continuity_sources':{**project.get('_continuity_sources',{}),scene['id']:str(source.relative_to(DATA))},
                '_continuity_preview':{**project.get('_continuity_preview',{}),scene['id']:True}}
    source=sorted((folder/f'frames-{engine}').glob('*.png'))[-1]
    checksum=hashlib.sha256(source.read_bytes()).hexdigest()
    return {**project,'_continuity_keys':{**project.get('_continuity_keys',{}),scene['id']:checksum},
            '_continuity_sources':{**project.get('_continuity_sources',{}),scene['id']:str(source.relative_to(DATA))}}

def available_context(scene,project,parent):
    if scene.get('selected_take'):return project
    try:return continuation_context(scene,project,parent)
    except ValueError:return project  # Ungenerated shots still appear in the storyboard.

def scene_engine(scene,project):
    choice=scene.get('video_engine','project')
    return project.get('video_engine','wan22') if choice=='project' else choice
def benchmark(model,metrics):
    receipt=json.loads((MODELS/model/'verified.json').read_text())
    write_json(ROOT/'reports'/f'{model}-benchmark.json',{'status':'inference_passed','model':model,'revision':receipt['revision'],'timestamp':time.time(),'metrics':metrics})

def store_frames(frames, destination):
    """Publish a complete frame sequence without reusing tails from interrupted copies."""
    destination=Path(destination).resolve();parent=destination.parent
    staging=parent/(destination.name+'.staging-'+uuid.uuid4().hex)
    archive=parent/(destination.name+'.interrupted-'+uuid.uuid4().hex)
    if not all(p.resolve().is_relative_to(parent) for p in (staging,archive,destination)):
        raise ValueError('Frame storage must remain within its scene folder')
    staging.mkdir()
    for n,frame in enumerate(frames):shutil.copy2(frame,staging/f'{n:05}.png')
    if destination.exists():destination.rename(archive)
    staging.rename(destination)

def video_checkpoint(metrics_path, frame_dir):
    try:
        metrics=json.loads(Path(metrics_path).read_text())
        count=metrics.get('source_frames',0)
        if metrics.get('visual_review',{}).get('status')=='rejected' or not count:return None
        if len(list(Path(frame_dir).glob('*.png')))!=count:return None
        if not all((Path(frame_dir)/f'{n:05}.png').is_file() for n in range(count)):return None
        return metrics
    except (OSError,ValueError,TypeError):return None
def stamp(seconds):
    ms=round(seconds*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

class InferenceLock:
    def __init__(self):self.local=threading.Lock();self.file=FileLock(str(DATA/'film-render.lock'),thread_local=False)
    def acquire(self,blocking=False):
        if not self.local.acquire(blocking=blocking):return False
        try:self.file.acquire(timeout=0);return True
        except Timeout:self.local.release();return False
    def release(self):self.file.release();self.local.release()

def owner_alive(job):
    try:return abs(psutil.Process(job['owner_pid']).create_time()-job['owner_started'])<.01
    except (KeyError,psutil.Error):return False

class Pipeline:
    def __init__(self):
        self.cancel=threading.Event();self.lock=InferenceLock();self.comfy=Comfy();self.child=None
        self.workers={}
        for j in records('jobs'):
            if j['state'] in ('running','queued','preparing') and not owner_alive(j):
                j.update(state='interrupted',message='Application stopped. Resume from completed assets.');save('jobs',j['id'],j,j['project'])
    def launch(self,project,action='render',scene=None):
        project=snapshot_project(project)
        job=dict(id=uuid.uuid4().hex,project=project['id'],action=action,scene=scene,state='queued',progress=0,message='Queued',created=time.time(),metrics=[],snapshot=project,owner_pid=os.getpid(),owner_started=psutil.Process().create_time())
        save('jobs',job['id'],job,project['id'])
        worker=object.__new__(Pipeline)
        worker.cancel=threading.Event();worker.comfy=Comfy();worker.child=None;worker.lock=self.lock
        self.workers[job['id']]=worker
        def run():
            try:
                while not self.lock.acquire(False):
                    if worker.cancel.wait(.25):
                        job.update(state='cancelled',message='Queued render cancelled');save('jobs',job['id'],job,project['id']);return
                worker.execute(project,job)
            finally:self.workers.pop(job['id'],None)
        threading.Thread(target=run,daemon=True).start()
        return job

    def cancel_job(self,id):
        if id in self.workers:self.workers[id].cancel.set();return True
        self.cancel.set();return False

    def stop(self):
        self.cancel.set()
        for worker in list(self.workers.values()):worker.cancel.set()

    def heavy(self,label,fn,*args,**kwargs):
        with lease('rendering',label,self.cancel,min_ram_gb=5 if label=='Wan animation' else 4,min_vram_mb=4500):
            try:return fn(*args,**kwargs)
            finally:self.comfy.stop()

    def identity_image(self,scene,project,image):
        from .styles import prompts
        from .studio_document import read
        reference=scene.get('reference')
        descriptions=[]
        for id in scene.get('characters',[]):
            character=project.get('_library',{}).get(id) or read('library',id)
            descriptions.append(character['name']+': '+character['description']+'. '+character['wardrobe']+'. '+character['continuity'])
            if not reference and character['references']:
                ref=character['references'][0]
                reference=(project.get('_reference_assets',{}).get(ref) or read('assets',ref))['path']
        if scene.get('location'):
            location=project.get('_library',{}).get(scene['location']) or read('library',scene['location']);descriptions.append(location['name']+': '+location['description'])
        if not reference:raise ValueError('Choose a reference image for identity conditioning')
        direction=prompts({**scene,'prompt':scene['prompt']+'\n'+'\n'.join(descriptions)},project['style'],project.get('camera_preset','auto'))
        width,height={'9:16':(576,1024),'16:9':(1024,576),'1:1':(768,768)}[project['aspect']]
        request=dict(models=str(MODELS),reference=str(safe_path(reference)),output=str(image),prompt=direction['positive'],negative=direction['negative'],width=width,height=height,seed=scene['seed'],strength=scene.get('reference_strength',.65))
        path=image.with_suffix('.request.json');write_json(path,request)
        with lease('rendering','Reference-conditioned keyframe',self.cancel,min_ram_gb=4,min_vram_mb=4500):
            self.command([ROOT/'.venv-comfy/Scripts/python.exe',ROOT/'scripts/reference_worker.py',path],image.with_suffix('.log'))
        return json.loads(Path(str(image)+'.json').read_text())
    def command(self,args,log,cwd=None,timeout=3600):
        with open(log,'a',encoding='utf-8') as f:
            self.child=subprocess.Popen([str(x) for x in args],cwd=cwd,stdout=f,stderr=subprocess.STDOUT,creationflags=0x08000000)
            started=time.time()
            while self.child.poll() is None:
                if self.cancel.is_set() or time.time()-started>timeout:
                    self.child.terminate();self.child.wait(timeout=15)
                    if self.cancel.is_set():raise InterruptedError('Job cancelled')
                    raise TimeoutError('Stage timed out')
                time.sleep(.3)
            if self.child.returncode:raise RuntimeError(f'Process failed ({self.child.returncode}): '+Path(log).read_text(encoding='utf-8',errors='replace')[-2500:])
            self.child=None
    def audio(self,task,output,**kw):
        req=dict(task=task,output=str(output),models=str(MODELS),**kw)
        request=output.with_suffix('.request.json');request.write_text(json.dumps(req),encoding='utf-8')
        environment='.venv-qwen' if task=='qwen' else '.venv-audio'
        with lease('rendering','Speech / transcription',self.cancel):
            self.command([ROOT/environment/'Scripts/python.exe',ROOT/'scripts/audio_worker.py',request],output.with_suffix('.log'))
        metrics=json.loads(Path(str(output)+'.json').read_text())
        benchmark(task,metrics)
        return metrics
    def launch_benchmark(self,model):
        if not self.lock.acquire(False):raise RuntimeError('Another inference job is active')
        self.cancel.clear();job=dict(id=uuid.uuid4().hex,project='benchmark-'+model,model=model,action='benchmark',state='queued',progress=0,message='Preparing benchmark',created=time.time(),owner_pid=os.getpid(),owner_started=psutil.Process().create_time())
        save('jobs',job['id'],job,job['project'])
        def run():
            def report(message):
                job.update(state='running',message=message);save('jobs',job['id'],job,job['project'])
            try:
                require_resources(model in ('sdxl','wan22','ltx','qwen','ace'))
                if not (MODELS/model/'verified.json').exists():raise RuntimeError('Install and verify this model first')
                folder=DATA/'benchmarks'/model/job['id'];folder.mkdir(parents=True,exist_ok=True)
                scene={'prompt':'Fantasy anime, a tiny emerald green baby dragon sitting beside a glowing egg on a wooden apartment table, warm light.','motion':'The tiny dragon blinks and slowly turns its head.','seed':142}
                if model=='sdxl':
                    report('Loading SDXL and generating a real keyframe');image,metrics=self.heavy('SDXL benchmark',self.comfy.image,scene,'Fantasy anime','9:16',self.cancel,report);shutil.copy2(image,folder/'output.png');benchmark(model,metrics)
                elif model in ('wan22','ltx'):
                    candidates=list(DATA.glob('projects/*/scene_2/*/keyframe.png')) or list(DATA.glob('projects/*/scene_*/*/keyframe.png'))
                    image=max(candidates,key=lambda p:p.stat().st_mtime) if candidates else None
                    if not image:raise RuntimeError('Generate a keyframe before the Wan benchmark')
                    report('Loading video model and generating real motion')
                    if model=='ltx':frames,metrics=self.heavy('LTX benchmark',ltx_video,self.comfy,scene,image,'9:16',self.cancel,report,frames=33)
                    else:frames,metrics=self.heavy('Wan benchmark',self.comfy.video,scene,image,'9:16',self.cancel,report,frames=41,resolution=(704,1280),steps=30)
                    for n,f in enumerate(frames):shutil.copy2(f,folder/f'{n:05}.png')
                    benchmark(model,metrics)
                elif model=='ace':
                    report('Generating original local instrumental music')
                    source,metrics=self.heavy('Music benchmark',generate_music,self.comfy,15,self.cancel,report)
                    shutil.copy2(source,folder/'music.flac');benchmark(model,metrics)
                elif model=='realesrgan':
                    image=next(iter(DATA.glob('projects/*/scene_*/*/keyframe.png')),None)
                    if not image:raise RuntimeError('Generate a keyframe before testing the upscaler')
                    report('Upscaling a real generated frame');self.upscale(image,folder/'enhanced.png')
                elif model in ('kokoro','qwen'):
                    report('Generating real local speech');self.audio(model,folder/'speech.wav',text='I came home and found something impossible.')
                elif model=='whisper':
                    voice=next(iter(DATA.glob('projects/*/scene_*/*/voice.wav')),None)
                    if not voice:raise RuntimeError('Generate narration before the transcription benchmark')
                    report('Transcribing real narration');self.audio('whisper',folder/'transcription',input=str(voice))
                elif model=='hindi-voices':
                    report('Generating Hindi pronunciation preview')
                    metrics=self.audio('kokoro',folder/'speech.wav',text='नमस्ते। आज हम एक नई कहानी बनाएंगे।',speaker='hf_alpha',language='Hindi')
                    benchmark(model,metrics)
                elif model=='ip-adapter':
                    image=next(iter(DATA.glob('projects/*/scene_*/*/keyframe.png')),None)
                    if not image:raise ValueError('Generate a keyframe before testing reference conditioning')
                    scene.update(reference=str(image.relative_to(DATA)),reference_mode='identity')
                    metrics=self.identity_image(scene,{'style':'Fantasy anime','aspect':'9:16'},folder/'output.png')
                    benchmark(model,metrics)
                elif model=='editor-ai':
                    from .studio_ai import complete,EDITOR_INSTRUCTION,IntentPlan
                    report('Loading the local editing assistant')
                    result=complete('local','',EDITOR_INSTRUCTION,json.dumps({'instruction':'Mute the selected clip','selected_clip':'test-clip','clips':[{'id':'test-clip','track':'video'}]}),IntentPlan.model_json_schema(),self.cancel)
                    plan=IntentPlan.model_validate(result)
                    if len(plan.actions)!=1 or plan.actions[0].type!='set_volume' or plan.actions[0].value!=0:raise ValueError('Assistant did not return the expected mute proposal')
                    write_json(folder/'proposal.json',plan.model_dump());benchmark(model,{'scope':'one real structured mute command','proposal':plan.model_dump()})
                else:raise ValueError('Unknown model')
                job.update(state='completed',message='Real inference benchmark passed',progress=100,finished=time.time())
            except InterruptedError:job.update(state='cancelled',message='Benchmark cancelled')
            except Exception as e:
                job.update(state='failed',message=str(e))
                (ROOT/'reports'/f'{model}-benchmark.json').write_text(json.dumps({'status':'inference_failed','error':str(e),'timestamp':time.time()},indent=2))
            finally:self.comfy.stop();save('jobs',job['id'],job,job['project']);self.lock.release()
        threading.Thread(target=run,daemon=True).start();return job

    def dialogue(self,scene,project,folder):
        from .studio_document import read
        parts=[];utterances=[];offset=0
        for index,line in enumerate(scene['dialogue']):
            character=(project.get('_library',{}).get(line['character']) or read('library',line['character'])) if line.get('character') else {}
            voice=line.get('voice') or character.get('voice') or scene.get('voice') or project.get('voice','af_heart')
            if project.get('language') in ('Hindi','Hinglish') and voice=='af_heart':voice='hf_alpha'
            if project.get('language') in ('Hindi','Hinglish') and voice.startswith('qwen_'):
                raise ValueError('Choose a Kokoro Hindi voice for every Hindi or Hinglish dialogue speaker.')
            task='qwen' if voice.startswith('qwen_') else 'kokoro'
            speech=folder/f'dialogue-{index}.wav'
            if not speech.exists():self.audio(task,speech,text=line['text'],speaker=voice.removeprefix('qwen_'),language=project.get('language','English'))
            metrics=read_json(Path(str(speech)+'.json'))
            utterances.append({'character':line.get('character'),'voice':voice,'text':line['text'],'start':offset,'end':offset+metrics['duration']})
            offset+=metrics['duration'];parts.append(speech.name)
        (folder/'dialogue-concat.txt').write_text('\n'.join(f"file '{p}'" for p in parts))
        self.command([ffmpeg(),'-y','-v','error','-f','concat','-safe','0','-i','dialogue-concat.txt','-ac','1','-ar','24000','voice.wav'],folder/'dialogue.log',cwd=folder)
        write_json(folder/'voice.wav.json',{'engine':'multi_character_local_speech','duration':offset,'utterances':utterances})
    def upscale(self,source,destination):
        from PIL import Image
        started=time.time();tool=ROOT/'runtime/realesrgan'
        with lease('rendering','Image enhancement',self.cancel):
            self.command([tool/'realesrgan-ncnn-vulkan.exe','-i',source,'-o',destination,'-m',tool/'models','-n','realesr-animevideov3','-s','2','-t','128','-j','1:1:1','-f','png'],destination.with_suffix('.log'))
        with Image.open(source) as im:original=im.size
        with Image.open(destination) as im:result=im.size;im.verify()
        if result!=(original[0]*2,original[1]*2):raise RuntimeError('Upscaler dimensions failed validation')
        metrics={'engine':'realesrgan-ncnn-vulkan','model':'realesr-animevideov3-x2','seconds':round(time.time()-started,3),'input_size':original,'output_size':result}
        benchmark('realesrgan',metrics);return metrics
    def upscale_sequence(self,source,destination):
        from PIL import Image
        frames=sorted(Path(source).glob('*.png'))
        def valid(frame):
            target=destination/frame.name
            try:
                with Image.open(frame) as original:size=original.size
                with Image.open(target) as enhanced:
                    if enhanced.size!=(size[0]*2,size[1]*2):return False
                    enhanced.verify()
                return True
            except (OSError,ValueError):return False
        if frames and all(valid(frame) for frame in frames):return
        if not frames:raise RuntimeError('No generated frames available for enhancement')
        tool=ROOT/'runtime/realesrgan';started=time.time()
        with lease('rendering','Video enhancement',self.cancel):
            self.command([tool/'realesrgan-ncnn-vulkan.exe','-i',source,'-o',destination,'-m',tool/'models','-n','realesr-animevideov3','-s','2','-t','128','-j','1:1:1','-f','png'],destination/'enhancement.log')
        if not all(valid(frame) for frame in frames):raise RuntimeError('Enhanced sequence is incomplete or has invalid dimensions')
        metrics={'engine':'realesrgan-ncnn-vulkan','model':'realesr-animevideov3-x2','seconds':round(time.time()-started,3),'frames':len(frames),'batch_directory':True}
        write_json(destination/'enhancement.json',metrics);benchmark('realesrgan',metrics)

    def preview_motion(self, frames, duration, folder):
        """Encode the native take for review without publishing a film export."""
        preview = folder/'motion-preview.mp4'
        temporary = folder/'motion-preview.partial.mp4'
        log = folder/'motion-preview.log'
        with cpu_lease('Shot preview', self.cancel):
            try:
                self.command([ffmpeg(), '-y', '-v', 'error', '-framerate', '24',
                              '-i', frames/'%05d.png', '-t', str(duration),
                              '-an', '-c:v', 'libx264', '-threads', '2', '-preset', 'fast',
                              '-pix_fmt', 'yuv420p', '-movflags', '+faststart', temporary], log)
                self.command([ffmpeg(), '-v', 'error', '-xerror', '-i', temporary,
                              '-f', 'null', '-'], log)
                temporary.replace(preview)
            finally:
                temporary.unlink(missing_ok=True)
        return preview

    def execute(self,project,job):
        folder=DATA/'projects'/project['id'];folder.mkdir(parents=True,exist_ok=True)
        def report(message,progress=None):
            job.update(message=message,state='running',updated=time.time())
            if progress is not None:job['progress']=progress
            save('jobs',job['id'],job,project['id'])
        try:
            require_resources()
            scenes=project['scenes'];assets=[];full_project=project;previous=None
            native=project.get('motion_timing')=='native'
            motion_only=job['action']=='motion'
            if motion_only and (
                not native or project['mode']!='cinema' or
                job['scene'] not in {shot['id'] for shot in scenes}
            ):
                raise ValueError('Select one shot in native AI animation mode.')
            if native and project['mode']=='hybrid':raise ValueError('Choose AI animation for every shot, or a separate storyboard preview. Hybrid still-image output is not continuous animation.')
            for i,requested_scene in enumerate(scenes):
                scene,project=take_context(requested_scene,full_project)
                if not scene.get('selected_take'):
                    if motion_only and scene['id']!=job['scene']:
                        project=available_context(scene,project,previous)
                    else:
                        project=continuation_context(scene,project,previous)
                previous=(scene,project)
                if job['scene'] and scene['id']!=job['scene']:continue
                if motion_only and (project['mode']!='cinema' or project.get('motion_timing')!='native'):
                    raise ValueError('Create a new native motion take from this shot.')
                if self.cancel.is_set():raise InterruptedError('Job cancelled')
                key=scene_key(scene,project);sfolder=folder/scene['id']/key;sfolder.mkdir(parents=True,exist_ok=True)
                if not (sfolder/'take.json').exists():
                    write_json(sfolder/'take.json',{'scene':scene,'style':project['style'],'aspect':project['aspect'],'camera':project.get('camera_preset','auto'),'voice':project.get('voice','af_heart'),'language':project.get('language','English'),'mode':project['mode'],'motion_timing':project.get('motion_timing','legacy_fit'),'engine':scene_engine(scene,project),'library':project.get('_library',{}),'reference_assets':project.get('_reference_assets',{}),'created':time.time()})
                if not scene.get('selected_take'):
                    if motion_only:stage_cache.restore(scene,project,sfolder,stages=('image','video'))
                    else:stage_cache.restore(scene,project,sfolder)
                elif not motion_only and job['action']=='render':
                    stage_cache.restore(scene,project,sfolder,stages=('speech',))
                image=sfolder/'keyframe.png';metricsfile=sfolder/'image-metrics.json'
                report(f'Scene {i+1}: preparing keyframe',i/len(scenes)*70)
                if not image.exists():
                    if scene.get('locked'):raise ValueError('Locked take image is missing. Restore the take or unlock before regenerating.')
                    if project.get('_continuity_preview',{}).get(scene['id']):
                        source=project['_continuity_sources'][scene['id']]
                        metrics=self.identity_image({**scene,'reference':source},project,image)
                        write_json(metricsfile,{**metrics,'purpose':'reference-conditioned storyboard only','source':source})
                    elif scene.get('reference_mode')=='identity' and not (scene.get('continuity')=='continue' and i>0):
                        metrics=self.identity_image(scene,project,image);write_json(metricsfile,metrics)
                    elif scene.get('continuity')=='continue' and i>0:
                        source=safe_path(project['_continuity_sources'][scene['id']])
                        shutil.copy2(source,image)
                        write_json(metricsfile,{'engine':'previous_generated_frame','source':str(source.relative_to(DATA)),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()})
                    elif scene.get('reference'):
                        source=safe_path(scene['reference'])
                        if not source.is_file():raise RuntimeError('Reference image is missing')
                        shutil.copy2(source,image);metricsfile.write_text(json.dumps({'engine':'user_reference'}))
                    else:
                        if not (MODELS/'sdxl/verified.json').exists():raise RuntimeError('SDXL is not installed and verified. Open Models to install it.')
                        source,metrics=self.heavy('SDXL keyframe',self.comfy.image,scene,project['style'],project['aspect'],self.cancel,report,project.get('camera_preset','auto'))
                        shutil.copy2(source,image);metricsfile.write_text(json.dumps({'engine':'sdxl',**metrics},indent=2))
                        benchmark('sdxl',metrics)
                    self.comfy.stop()
                if not scene.get('selected_take'):stage_cache.publish(scene,project,sfolder)
                if job['action']=='image':continue
                use_video=project['mode']=='cinema' or (project['mode']=='hybrid' and i==min(1,len(scenes)-1))
                engine=scene_engine(scene,project)
                frame_dir=sfolder/f'frames-{engine}';vm=sfolder/f'video-{engine}-metrics.json'
                if use_video and video_checkpoint(vm,frame_dir) is None:
                    if scene.get('locked'):raise ValueError('Locked take has no verified animation. Unlock it to generate motion.')
                    if not (MODELS/engine/'verified.json').exists():raise RuntimeError(f'{engine} is not installed and verified. No substitute motion was generated.')
                    motion_scene=scene if scene.get('motion_seed') is None else {**scene,'seed':scene['motion_seed']}
                    for attempt in range(3):
                        try:
                            report(f'Scene {i+1}: {engine} animation'+(' · recovery settings' if attempt else ''))
                            options=dict(recovery=bool(attempt) and not native,style=project['style'],camera=project.get('camera_preset','auto'))
                            if native:
                                options.update(frames=motion.frame_count(scene['duration']),prompt_override=motion.direction(scene))
                                if attempt and engine=='wan22':options['resolution']={'9:16':(512,896),'16:9':(896,512),'1:1':(640,640)}[project['aspect']]
                            if engine=='ltx':frames,metrics=self.heavy('LTX animation',ltx_video,self.comfy,motion_scene,image,project['aspect'],self.cancel,report,**options)
                            else:frames,metrics=self.heavy('Wan animation',self.comfy.video,motion_scene,image,project['aspect'],self.cancel,report,**options)
                            store_frames(frames,frame_dir)
                            write_json(vm,{'engine':engine,**metrics});benchmark(engine,metrics);break
                        except InterruptedError:raise
                        except Exception as e:
                            (sfolder/f'video-failure-{attempt}.txt').write_text(str(e),encoding='utf-8')
                            if attempt==2:raise
                        finally:self.comfy.stop()
                if motion_only:
                    metrics=read_json(vm)
                    motion.source_rate(metrics['source_frames'],scene['duration'],True,metrics.get('source_fps',24))
                    inspection=motion.inspect_frames(frame_dir)
                    write_json(sfolder/'motion-inspection.json',inspection)
                    if not scene.get('selected_take'):
                        stage_cache.publish(scene,project,sfolder)
                    report('Encoding shot preview',90)
                    preview=self.preview_motion(frame_dir,scene['duration'],sfolder)
                    job.update(state='completed',progress=100,message='Take ready to review',
                               finished=time.time(),output=str(preview.relative_to(DATA)),
                               result={'take_id':key,'scene':scene['id'],'near_static':inspection['near_static']})
                    return
                report(f'Scene {i+1}: local narration')
                voice=sfolder/'voice.wav'
                narration=' '.join(line['text'] for line in scene.get('dialogue',[])) or scene.get('narration','')
                if scene.get('dialogue') and not voice.exists():self.dialogue(scene,project,sfolder)
                if narration and not voice.exists():
                    selected_voice=scene.get('voice') or project.get('voice','af_heart')
                    if project.get('language') in ('Hindi','Hinglish') and selected_voice=='af_heart':selected_voice='hf_alpha'
                    if scene.get('characters') and not scene.get('voice'):
                        from .studio_document import read
                        selected_voice=(project.get('_library',{}).get(scene['characters'][0]) or read('library',scene['characters'][0])).get('voice') or selected_voice
                    engine='qwen' if selected_voice.startswith('qwen_') else 'kokoro'
                    if project.get('language') in ('Hindi','Hinglish') and engine=='qwen':raise ValueError('Choose a Kokoro Hindi voice for this character or scene.')
                    if not (MODELS/engine/'verified.json').exists():raise RuntimeError(f'{engine} is not installed and verified')
                    self.audio(engine,voice,text=scene['narration'],speaker=selected_voice.removeprefix('qwen_'),language=project.get('language','English'))
                voice_metrics=json.loads(Path(str(voice)+'.json').read_text()) if voice.exists() else {'duration':0}
                duration=max(scene['duration'],voice_metrics['duration']+.35)
                if native and use_video:
                    metrics=read_json(vm)
                    motion.source_rate(metrics['source_frames'],duration,True,metrics.get('source_fps',24))
                    if not (sfolder/'motion-inspection.json').exists():write_json(sfolder/'motion-inspection.json',motion.inspect_frames(frame_dir))
                transcript=sfolder/'transcript.json'
                if voice.exists() and not transcript.exists():
                    if not (MODELS/'whisper/verified.json').exists():raise RuntimeError('Whisper Small is not installed and verified')
                    tm=self.audio('whisper',sfolder/'transcription',input=str(voice),language='hi' if project.get('language')=='Hindi' else None if project.get('language')=='Hinglish' else 'en')
                    if not tm['segments']:raise RuntimeError('No speech detected in generated narration')
                    expected=set(re.findall(r'\w+',narration.lower()));actual=set(re.findall(r'\w+',' '.join(s['text'] for s in tm['segments']).lower()))
                    tm['script_word_recall']=len(expected&actual)/max(1,len(expected))
                    if tm['script_word_recall']<.65:raise RuntimeError('Transcription does not match narration; speech requires review')
                    write_json(transcript,tm)
                if not scene.get('selected_take'):stage_cache.publish(scene,project,sfolder)
                assets.append(dict(scene=scene,folder=sfolder,image=image,frames=frame_dir if use_video else None,voice=voice if voice.exists() else None,duration=duration,transcript=json.loads(transcript.read_text()) if transcript.exists() else {'segments':[]}))
            project=full_project
            self.comfy.stop()
            if job['action']=='image':
                job.update(state='completed',message='Keyframes generated',progress=100)
            else:
                if project.get('music'):
                    if not (MODELS/'ace/verified.json').exists():raise RuntimeError('Install and verify ACE-Step before enabling generated music')
                    music_folder=folder/'music'/fingerprint([project['style'],sum(a['duration'] for a in assets),project['scenes'][0]['seed']]);music_folder.mkdir(parents=True,exist_ok=True)
                    music_path=music_folder/'music.flac'
                    if not music_path.exists() or not (music_folder/'metrics.json').exists():
                        report('Composing local instrumental music',75)
                        source,metrics=self.heavy('Original music',generate_music,self.comfy,sum(a['duration'] for a in assets),self.cancel,report,project['scenes'][0]['seed'],project['style'])
                        shutil.copy2(source,music_path);write_json(music_folder/'metrics.json',metrics);benchmark('ace',metrics)
                    self.comfy.stop()
                    project={**project,'music_path':str(music_path)}
                report('Assembling timeline and captions',80)
                result=self.assemble(project,assets,folder,job,report)
                job.update(state='completed',progress=100,message='Motion draft ready · review action and continuity' if native and project['mode']=='cinema' else 'Storyboard preview ready' if project['mode']=='storyboard' else 'Export ready',output=str(result.relative_to(DATA)))
            job['finished']=time.time()
        except InterruptedError as e:job.update(state='cancelled',message=str(e))
        except Exception as e:
            import traceback
            job.update(state='failed',message=str(e),error=traceback.format_exc())
            (folder/f'failure-{job["id"]}.txt').write_text(job['error'],encoding='utf-8')
        finally:
            self.comfy.stop();save('jobs',job['id'],job,project['id']);self.lock.release()
    def assemble(self,project,assets,folder,job,report):
        export=folder/'exports'/job['id'];export.mkdir(parents=True,exist_ok=True)
        write_json(export/'render-snapshot.json',project)
        w,h={'9:16':(720,1280),'16:9':(1280,720),'1:1':(960,960)}[project['aspect']]
        offset=0;captions=[];clips=[];manifest=[]
        for i,a in enumerate(assets):
            clip=export/f'scene-{i}.mp4';d=a['duration'];args=[ffmpeg(),'-y','-hide_banner','-loglevel','warning']
            if project.get('enhance'):
                if not (MODELS/'realesrgan/verified.json').exists():raise RuntimeError('Install the anime upscaler before enabling enhancement')
                enhanced=a['folder']/('enhanced-'+a['frames'].name if a['frames'] else 'enhanced-image');enhanced.mkdir(exist_ok=True)
                sources=sorted(a['frames'].glob('*.png')) if a['frames'] else [a['image']]
                report(f'Enhancing scene {i+1} detail',80+i/len(assets)*10)
                if a['frames']:self.upscale_sequence(a['frames'],enhanced)
                else:
                    target=enhanced/a['image'].name
                    if not target.exists():self.upscale(a['image'],target)
                a={**a,'frames':enhanced if a['frames'] else None,'image':enhanced/a['image'].name}
            if a['frames']:
                count=len(list(a['frames'].glob('*.png')))
                rate=motion.source_rate(count,d,project.get('motion_timing')=='native')
                args+=['-framerate',str(rate),'-i',a['frames']/'%05d.png']
                vf=f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=24'
                kind='AI motion at native 24 fps' if project.get('motion_timing')=='native' else 'Legacy AI motion (short source clip slowed to scene duration)'
            else:
                args+=['-loop','1','-i',a['image']]
                vf=fr'scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},zoompan=z=min(zoom+0.0004\,1.08):d=1:s={w}x{h}:fps=24'
                kind='Storyboard camera animation'
            if a['voice']:args+=['-i',a['voice']]
            else:args+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            args+=['-t',str(d),'-vf',vf,'-af','apad,'+normalize() if a['voice'] else 'apad','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2',clip]
            self.command(args,export/'ffmpeg.log');clips.append(clip)
            for s in a['transcript']['segments']:
                captions.append((offset+s['start'],offset+min(s['end'],d),s['text'].strip()))
            from .film_review import digest
            manifest.append(dict(scene=a['scene']['id'],start=offset,duration=d,kind=kind,source=str(a['folder']),sha256=digest(clip),enhanced=project.get('enhance',False),script_word_recall=a['transcript'].get('script_word_recall')))
            offset+=d
        srt=export/'captions.srt';srt.write_text('\n\n'.join(f'{i+1}\n{stamp(s)} --> {stamp(e)}\n{t}' for i,(s,e,t) in enumerate(captions)),encoding='utf-8')
        concat=export/'concat.txt';concat.write_text('\n'.join(f"file '{c.name}'" for c in clips),encoding='utf-8')
        output=export/'film.mp4'
        vf="subtitles=captions.srt:force_style='FontName=Arial,FontSize=18,Outline=2,MarginV=40'" if captions else 'null'
        inputs=['-f','concat','-safe','0','-i','concat.txt']
        audio_mix='[0:a]alimiter=limit=0.89:level=0:latency=1[a]'
        if project.get('music_path'):
            inputs+=['-i',project['music_path']]
            audio_mix=f'[0:a]asplit=2[narration][control];[1:a]atrim=duration={offset},aformat=channel_layouts=stereo,{normalize(-24,-3,9)},aresample=48000,afade=t=in:d=0.5,afade=t=out:st={max(0,offset-1.2)}:d=1.2[bed];[bed][control]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=400[ducked];[narration][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=0:latency=1[a]'
        self.command([ffmpeg(),'-y','-hide_banner','-loglevel','warning','-filter_complex_threads','1',*inputs,'-filter_complex',f'[0:v]{vf}[v];{audio_mix}','-map','[v]','-map','[a]','-c:v','libx264','-threads','2','-preset','fast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',output],export/'ffmpeg.log',cwd=export)
        report('Validating exported video',95)
        probe=json.loads(subprocess.check_output([ffmpeg('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(output)],creationflags=0x08000000))
        video=next(s for s in probe['streams'] if s['codec_type']=='video');audio=next(s for s in probe['streams'] if s['codec_type']=='audio')
        if (video['width'],video['height'])!=(w,h) or abs(float(probe['format']['duration'])-offset)>.5:raise RuntimeError('Export dimensions or duration failed validation')
        self.command([ffmpeg(),'-v','error','-i',output,'-f','null','-'],export/'decode-check.log')
        quality=dict(duration=float(probe['format']['duration']),width=w,height=h,video_codec=video['codec_name'],audio_codec=audio['codec_name'],decode_passed=True,caption_segments=len(captions),scenes=manifest,source_resolution_disclosure='Export is scaled. See per-scene metrics for native dimensions.',visual_review='required',ai_animation=any(a['frames'] for a in assets))
        quality.update(motion_timing=project.get('motion_timing','legacy_fit'),review_status='pending',animation_ready=False)
        write_json(export/'quality.json',quality)
        with FileLock(str(folder/'render-review.lock')):
            write_json(folder/'latest-export.json',{'path':str(output.relative_to(DATA)),'quality':quality})
        return output
