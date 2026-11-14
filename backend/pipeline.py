import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
import uuid
import os
import psutil
from filelock import FileLock,Timeout
from pathlib import Path
from .core import ROOT, DATA, MODELS, save, get, records, ffmpeg, safe_path, require_resources, write_json
from .comfy import Comfy
from .styles import VERSION
from .ltx import video as ltx_video
from .music import generate as generate_music

def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()[:16]
def scene_key(scene,project):return fingerprint([{k:v for k,v in scene.items() if k!='video_engine'},project['style'],project['aspect'],project.get('camera_preset','auto'),project.get('voice','af_heart'),VERSION])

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
    def __init__(self):self.local=threading.Lock();self.file=FileLock(str(DATA/'inference.lock'),thread_local=False)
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
        for j in records('jobs'):
            if j['state'] in ('running','queued','preparing') and not owner_alive(j):
                j.update(state='interrupted',message='Application stopped. Resume from completed assets.');save('jobs',j['id'],j,j['project'])
    def launch(self,project,action='render',scene=None):
        if not self.lock.acquire(blocking=False):raise RuntimeError('Another job is active. Wait or cancel it first.')
        self.cancel.clear()
        job=dict(id=uuid.uuid4().hex,project=project['id'],action=action,scene=scene,state='queued',progress=0,message='Queued',created=time.time(),metrics=[],owner_pid=os.getpid(),owner_started=psutil.Process().create_time())
        save('jobs',job['id'],job,project['id'])
        threading.Thread(target=self.execute,args=(project,job),daemon=True).start()
        return job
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
                    report('Loading SDXL and generating a real keyframe');image,metrics=self.comfy.image(scene,'Fantasy anime','9:16',self.cancel,report);shutil.copy2(image,folder/'output.png');benchmark(model,metrics)
                elif model in ('wan22','ltx'):
                    candidates=list(DATA.glob('projects/*/scene_2/*/keyframe.png')) or list(DATA.glob('projects/*/scene_*/*/keyframe.png'))
                    image=max(candidates,key=lambda p:p.stat().st_mtime) if candidates else None
                    if not image:raise RuntimeError('Generate a keyframe before the Wan benchmark')
                    report('Loading video model and generating real motion')
                    if model=='ltx':frames,metrics=ltx_video(self.comfy,scene,image,'9:16',self.cancel,report,frames=33)
                    else:frames,metrics=self.comfy.video(scene,image,'9:16',self.cancel,report,frames=41,resolution=(704,1280),steps=30)
                    for n,f in enumerate(frames):shutil.copy2(f,folder/f'{n:05}.png')
                    benchmark(model,metrics)
                elif model=='ace':
                    report('Generating original local instrumental music')
                    source,metrics=generate_music(self.comfy,15,self.cancel,report)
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
                else:raise ValueError('Unknown model')
                job.update(state='completed',message='Real inference benchmark passed',progress=100,finished=time.time())
            except InterruptedError:job.update(state='cancelled',message='Benchmark cancelled')
            except Exception as e:
                job.update(state='failed',message=str(e))
                (ROOT/'reports'/f'{model}-benchmark.json').write_text(json.dumps({'status':'inference_failed','error':str(e),'timestamp':time.time()},indent=2))
            finally:self.comfy.stop();save('jobs',job['id'],job,job['project']);self.lock.release()
        threading.Thread(target=run,daemon=True).start();return job
    def upscale(self,source,destination):
        from PIL import Image
        started=time.time();tool=ROOT/'runtime/realesrgan'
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
        self.command([tool/'realesrgan-ncnn-vulkan.exe','-i',source,'-o',destination,'-m',tool/'models','-n','realesr-animevideov3','-s','2','-t','128','-j','1:1:1','-f','png'],destination/'enhancement.log')
        if not all(valid(frame) for frame in frames):raise RuntimeError('Enhanced sequence is incomplete or has invalid dimensions')
        metrics={'engine':'realesrgan-ncnn-vulkan','model':'realesr-animevideov3-x2','seconds':round(time.time()-started,3),'frames':len(frames),'batch_directory':True}
        write_json(destination/'enhancement.json',metrics);benchmark('realesrgan',metrics)
    def execute(self,project,job):
        folder=DATA/'projects'/project['id'];folder.mkdir(parents=True,exist_ok=True)
        def report(message,progress=None):
            job.update(message=message,state='running',updated=time.time())
            if progress is not None:job['progress']=progress
            save('jobs',job['id'],job,project['id'])
        try:
            require_resources()
            scenes=project['scenes'];assets=[]
            for i,scene in enumerate(scenes):
                if job['scene'] and scene['id']!=job['scene']:continue
                if self.cancel.is_set():raise InterruptedError('Job cancelled')
                key=scene_key(scene,project);sfolder=folder/scene['id']/key;sfolder.mkdir(parents=True,exist_ok=True)
                image=sfolder/'keyframe.png';metricsfile=sfolder/'image-metrics.json'
                report(f'Scene {i+1}: preparing keyframe',i/len(scenes)*70)
                if not image.exists():
                    if scene.get('reference'):
                        source=safe_path(scene['reference'])
                        if not source.is_file():raise RuntimeError('Reference image is missing')
                        shutil.copy2(source,image);metricsfile.write_text(json.dumps({'engine':'user_reference'}))
                    else:
                        if not (MODELS/'sdxl/verified.json').exists():raise RuntimeError('SDXL is not installed and verified. Open Models to install it.')
                        source,metrics=self.comfy.image(scene,project['style'],project['aspect'],self.cancel,report,project.get('camera_preset','auto'))
                        shutil.copy2(source,image);metricsfile.write_text(json.dumps({'engine':'sdxl',**metrics},indent=2))
                        benchmark('sdxl',metrics)
                    self.comfy.stop()
                if job['action']=='image':continue
                use_video=project['mode']=='cinema' or (project['mode']=='hybrid' and i==min(1,len(scenes)-1))
                engine=scene_engine(scene,project)
                frame_dir=sfolder/f'frames-{engine}';vm=sfolder/f'video-{engine}-metrics.json'
                if use_video and video_checkpoint(vm,frame_dir) is None:
                    if not (MODELS/engine/'verified.json').exists():raise RuntimeError(f'{engine} is not installed and verified. No substitute motion was generated.')
                    for attempt in range(2):
                        try:
                            report(f'Scene {i+1}: {engine} animation'+(' · recovery settings' if attempt else ''))
                            options=dict(recovery=bool(attempt),style=project['style'],camera=project.get('camera_preset','auto'))
                            if engine=='ltx':frames,metrics=ltx_video(self.comfy,scene,image,project['aspect'],self.cancel,report,**options)
                            else:frames,metrics=self.comfy.video(scene,image,project['aspect'],self.cancel,report,**options)
                            store_frames(frames,frame_dir)
                            write_json(vm,{'engine':engine,**metrics});benchmark(engine,metrics);break
                        except InterruptedError:raise
                        except Exception as e:
                            (sfolder/f'video-failure-{attempt}.txt').write_text(str(e),encoding='utf-8')
                            if attempt:raise
                        finally:self.comfy.stop()
                report(f'Scene {i+1}: local narration')
                voice=sfolder/'voice.wav'
                if scene['narration'] and not voice.exists():
                    engine='qwen' if project.get('voice','').startswith('qwen_') else 'kokoro'
                    if not (MODELS/engine/'verified.json').exists():raise RuntimeError(f'{engine} is not installed and verified')
                    self.audio(engine,voice,text=scene['narration'],speaker=project.get('voice','af_heart').removeprefix('qwen_'))
                voice_metrics=json.loads(Path(str(voice)+'.json').read_text()) if voice.exists() else {'duration':0}
                duration=max(scene['duration'],voice_metrics['duration']+.35)
                transcript=sfolder/'transcript.json'
                if voice.exists() and not transcript.exists():
                    if not (MODELS/'whisper/verified.json').exists():raise RuntimeError('Whisper Small is not installed and verified')
                    tm=self.audio('whisper',sfolder/'transcription',input=str(voice))
                    if not tm['segments']:raise RuntimeError('No speech detected in generated narration')
                    expected=set(re.findall(r'\w+',scene['narration'].lower()));actual=set(re.findall(r'\w+',' '.join(s['text'] for s in tm['segments']).lower()))
                    tm['script_word_recall']=len(expected&actual)/max(1,len(expected))
                    if tm['script_word_recall']<.65:raise RuntimeError('Transcription does not match narration; speech requires review')
                    write_json(transcript,tm)
                assets.append(dict(scene=scene,folder=sfolder,image=image,frames=frame_dir if use_video else None,voice=voice if voice.exists() else None,duration=duration,transcript=json.loads(transcript.read_text()) if transcript.exists() else {'segments':[]}))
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
                        source,metrics=generate_music(self.comfy,sum(a['duration'] for a in assets),self.cancel,report,project['scenes'][0]['seed'],project['style'])
                        shutil.copy2(source,music_path);write_json(music_folder/'metrics.json',metrics);benchmark('ace',metrics)
                    self.comfy.stop()
                    project={**project,'music_path':str(music_path)}
                report('Assembling timeline and captions',80)
                result=self.assemble(project,assets,folder,job,report)
                job.update(state='completed',progress=100,message='Export ready',output=str(result.relative_to(DATA)))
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
                args+=['-framerate',str(count/d),'-i',a['frames']/'%05d.png']
                vf=f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=24'
                kind='AI motion (short source clip slowed to scene duration)'
            else:
                args+=['-loop','1','-i',a['image']]
                vf=fr'scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},zoompan=z=min(zoom+0.0004\,1.08):d=1:s={w}x{h}:fps=24'
                kind='Storyboard camera animation'
            if a['voice']:args+=['-i',a['voice']]
            else:args+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            args+=['-t',str(d),'-vf',vf,'-af','apad,loudnorm=I=-16:TP=-1.5:LRA=11','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2',clip]
            self.command(args,export/'ffmpeg.log');clips.append(clip)
            for s in a['transcript']['segments']:
                captions.append((offset+s['start'],offset+min(s['end'],d),s['text'].strip()))
            manifest.append(dict(scene=a['scene']['id'],start=offset,duration=d,kind=kind,source=str(a['folder']),enhanced=project.get('enhance',False),script_word_recall=a['transcript'].get('script_word_recall')))
            offset+=d
        srt=export/'captions.srt';srt.write_text('\n\n'.join(f'{i+1}\n{stamp(s)} --> {stamp(e)}\n{t}' for i,(s,e,t) in enumerate(captions)),encoding='utf-8')
        concat=export/'concat.txt';concat.write_text('\n'.join(f"file '{c.name}'" for c in clips),encoding='utf-8')
        output=export/'film.mp4'
        # A synthesized original chime is a sound effect, never represented as AI inference.
        self.command([ffmpeg(),'-y','-hide_banner','-loglevel','warning','-f','lavfi','-i','sine=frequency=880:duration=0.4:sample_rate=48000','-af','afade=t=out:st=0:d=0.4,volume=0.08',export/'original-chime.wav'],export/'ffmpeg.log')
        vf="subtitles=captions.srt:force_style='FontName=Arial,FontSize=18,Outline=2,MarginV=40'" if captions else 'null'
        inputs=['-f','concat','-safe','0','-i','concat.txt','-i','original-chime.wav']
        audio_mix='[1:a]adelay=800|800[sfx];[0:a][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]'
        if project.get('music_path'):
            inputs+=['-i',project['music_path']]
            audio_mix=f'[0:a]asplit=2[narration][control];[2:a]atrim=duration={offset},loudnorm=I=-24:TP=-3:LRA=9,afade=t=in:d=0.5,afade=t=out:st={max(0,offset-1.2)}:d=1.2[bed];[bed][control]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=400[ducked];[1:a]adelay=800|800[sfx];[narration][ducked][sfx]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.95[a]'
        self.command([ffmpeg(),'-y','-hide_banner','-loglevel','warning',*inputs,'-filter_complex',f'[0:v]{vf}[v];{audio_mix}','-map','[v]','-map','[a]','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',output],export/'ffmpeg.log',cwd=export)
        report('Validating exported video',95)
        probe=json.loads(subprocess.check_output([ffmpeg('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(output)],creationflags=0x08000000))
        video=next(s for s in probe['streams'] if s['codec_type']=='video');audio=next(s for s in probe['streams'] if s['codec_type']=='audio')
        if (video['width'],video['height'])!=(w,h) or abs(float(probe['format']['duration'])-offset)>.5:raise RuntimeError('Export dimensions or duration failed validation')
        self.command([ffmpeg(),'-v','error','-i',output,'-f','null','-'],export/'decode-check.log')
        quality=dict(duration=float(probe['format']['duration']),width=w,height=h,video_codec=video['codec_name'],audio_codec=audio['codec_name'],decode_passed=True,caption_segments=len(captions),scenes=manifest,source_resolution_disclosure='Export is scaled. See per-scene metrics for native dimensions.',visual_review='required',ai_animation=any(a['frames'] for a in assets))
        write_json(export/'quality.json',quality)
        write_json(folder/'latest-export.json',{'path':str(output.relative_to(DATA)),'quality':quality})
        return output
