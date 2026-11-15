import argparse
import io
import json
import os
import secrets
import threading
import time
import uuid
import requests
import psutil
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from typing import Literal
from .core import ROOT,DATA,MODELS,Project,get,save,records,safe_path,resources
from .pipeline import Pipeline,scene_key,video_checkpoint,scene_engine,snapshot_project,take_context,available_context
from .core import read_json
from .styles import STYLES,SHOTS,VERSION
from .storyboard import draft
from .auth import chatgpt
from . import scheduler
from .studio_api import router as studio_router
from .github_updates import router as update_router
from .studio_document import Conflict

TOKEN=os.environ.get('ORVYN_SESSION_TOKEN') or secrets.token_urlsafe(32)
pipeline=None
install_lock=threading.Lock()
install_status={}

@asynccontextmanager
async def lifespan(app):
    global pipeline
    from .migrations import migrate
    migrate()
    pipeline=Pipeline()
    yield
    pipeline.stop();scheduler.stop();pipeline.comfy.stop()
    if pipeline.child and pipeline.child.poll() is None:pipeline.child.terminate()

app=FastAPI(title='ORVYN Local Service',lifespan=lifespan,docs_url=None,redoc_url=None)
app.include_router(studio_router)
app.include_router(update_router)

@app.exception_handler(Conflict)
async def conflict_handler(request, exc):return JSONResponse({'detail':str(exc)},status_code=409)

@app.exception_handler(ValueError)
async def value_handler(request, exc):return JSONResponse({'detail':str(exc)},status_code=422)

@app.exception_handler(KeyError)
async def missing_handler(request, exc):return JSONResponse({'detail':'Requested item was not found'},status_code=404)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:1420','http://127.0.0.1:1420','http://tauri.localhost','https://tauri.localhost','tauri://localhost'],allow_methods=['GET','POST','PUT'],allow_headers=['Content-Type','Authorization'])

@app.middleware('http')
async def protect(request:Request,call_next):
    if request.method=='OPTIONS':return await call_next(request)
    supplied=request.headers.get('authorization','').removeprefix('Bearer ')
    # Media elements cannot set headers. A per-process random token is accepted for local media only.
    if request.url.path.startswith('/media/'):supplied=request.query_params.get('session',supplied)
    if request.url.path not in ('/health','/auth/callback') and not secrets.compare_digest(supplied,TOKEN):return JSONResponse({'detail':'Local session required'},status_code=401)
    return await call_next(request)

@app.get('/health')
def health():return {'service':'orvyn','version':'0.1.0','local_only':True}

@app.get('/diagnostics')
def diagnostics():return {'live':resources(),'hardware':json.loads((ROOT/'reports/hardware.json').read_text(encoding='utf-8-sig'))}

@app.get('/projects')
def projects():
    results=[]
    for project in records('projects'):
        cover=None
        try:
            latest=DATA/'projects'/project['id']/'latest-export.json'
            if latest.is_file():
                scenes=json.loads(latest.read_text()).get('quality',{}).get('scenes',[])
                if scenes:
                    candidate=Path(scenes[0]['source'])/'keyframe.png'
                    if candidate.resolve().is_relative_to(DATA.resolve()) and candidate.is_file():
                        cover=str(candidate.relative_to(DATA))
            if not cover and project.get('scenes'):
                reference=project['scenes'][0].get('reference')
                if reference and safe_path(reference).is_file():cover=reference
        except (OSError,ValueError,KeyError,TypeError):
            pass  # A missing preview must never prevent opening a project.
        results.append({**project,'cover':cover})
    return results

@app.get('/styles')
def style_catalog():return {'version':VERSION,'styles':STYLES,'shots':SHOTS}

class DraftRequest(BaseModel):
    script:str

@app.post('/storyboard/draft')
def draft_storyboard(body:DraftRequest):
    if not 3<=len(body.script.strip())<=30000:raise HTTPException(422,'Write a story between 3 and 30,000 characters')
    try:return {'scenes':draft(body.script),'method':'local_sentence_draft'}
    except ValueError as e:raise HTTPException(422,str(e))

@app.post('/projects')
def create_project(body:Project):
    p={**body.model_dump(),'id':uuid.uuid4().hex,'created':time.time()};save('projects',p['id'],p);return p

@app.put('/projects/{id}')
def edit_project(id:str,body:Project):
    old=get('projects',id)
    if not old:raise HTTPException(404,'Project not found')
    proposed={s.id:s.model_dump() for s in body.scenes}
    for scene in old['scenes']:
        if scene.get('locked'):
            changed=proposed.get(scene['id'])
            if changed is None:raise HTTPException(409,'Unlock approved shots before removing them')
            if changed.get('locked') and any(changed.get(k)!=v for k,v in scene.items() if k!='locked'):
                raise HTTPException(409,'Unlock approved shots before changing their generation settings')
    from . import stage_cache
    frozen=snapshot_project(old);previous=None
    for requested in frozen['scenes']:
        scene,context=take_context(requested,frozen)
        context=available_context(scene,context,previous);previous=(scene,context)
        if scene.get('selected_take'):continue
        folder=DATA/'projects'/id/scene['id']/scene_key(scene,context)
        if folder.exists():stage_cache.publish(scene,context,folder)
    p={**body.model_dump(),'id':id,'created':old['created']};save('projects',id,p);return p

@app.get('/projects/{id}/assets')
def project_assets(id:str):
    p=get('projects',id)
    if not p:raise HTTPException(404,'Project not found')
    from . import stage_cache
    frozen=snapshot_project(p);cache=stage_cache.load(p);results=[];previous=None
    for requested in frozen['scenes']:
        s,context=take_context(requested,frozen)
        context=available_context(s,context,previous);previous=(s,context)
        key=scene_key(s,context);folder=DATA/'projects'/id/s['id']/key;image_folder=video_folder=folder
        if not s.get('selected_take'):
            keys=stage_cache.keys(s,context)
            if not (folder/'keyframe.png').is_file() and keys['image'] in cache['image']:image_folder=safe_path(cache['image'][keys['image']])
            if keys['video'] in cache['video']:video_folder=safe_path(cache['video'][keys['video']])
        engine=scene_engine(s,context)
        metrics=video_checkpoint(video_folder/f'video-{engine}-metrics.json',video_folder/f'frames-{engine}')
        results.append({'scene':s['id'],'image':str((image_folder/'keyframe.png').relative_to(DATA)) if (image_folder/'keyframe.png').exists() else None,'ai_motion':metrics is not None,'source':{k:metrics.get(k) for k in ('source_width','source_height','source_frames','source_fps')} if metrics else None})
    latest=DATA/'projects'/id/'latest-export.json'
    return {'scenes':results,'export':json.loads(latest.read_text()) if latest.exists() else None}

@app.post('/assets')
async def upload(file:UploadFile=File(...)):
    content=await file.read(20*1024*1024+1)
    if len(content)>20*1024*1024:raise HTTPException(413,'Maximum reference size is 20 MB')
    try:
        im=Image.open(io.BytesIO(content));im.verify();im=Image.open(io.BytesIO(content));im.load()
        if im.width*im.height>40_000_000:raise ValueError('Image too large')
    except (UnidentifiedImageError,ValueError,OSError,Image.DecompressionBombError):raise HTTPException(422,'Upload a valid image under 40 megapixels')
    dest=DATA/'references'/f'{uuid.uuid4().hex}.png';dest.parent.mkdir(exist_ok=True)
    im.convert('RGB').save(dest)
    return {'path':str(dest.relative_to(DATA)),'width':im.width,'height':im.height}

class RenderRequest(BaseModel):
    action:Literal['render','image','motion']='render'
    scene:str|None=None

@app.post('/projects/{id}/generate')
def generate(id:str,body:RenderRequest):
    p=get('projects',id)
    if not p:raise HTTPException(404,'Project not found')
    if body.scene and body.scene not in [s['id'] for s in p['scenes']]:raise HTTPException(404,'Scene not found')
    if body.action=='motion' and (not body.scene or p['mode']!='cinema' or p.get('motion_timing')!='native'):
        raise HTTPException(422,'Select one shot in native AI animation mode.')
    try:return pipeline.launch(p,body.action,body.scene)
    except RuntimeError as e:raise HTTPException(409,str(e))

@app.get('/jobs')
def jobs():
    from .studio_document import read
    titles={p['id']:p['title'] for p in [*records('projects'),*read('documents')]}
    labels={'editor-export':'Timeline export','editor-preview':'Timeline preview',
            'proposal-preview':'Edit proposal preview','bundle-export':'Portable project',
            'open-in-editor':'Open film in editor','assistant':'AI editing','motion':'Shot motion'}
    return [{**job,'project_title':titles.get(job['project']),
             'action_title':labels.get(job.get('action'),'')} for job in records('jobs')]

@app.post('/jobs/{id}/cancel')
def cancel(id:str):
    j=get('jobs',id)
    if not j:raise HTTPException(404,'Job not found')
    if j['state'] not in ('running','queued'):raise HTTPException(409,'Job is not active')
    if j.get('owner_pid') and j['owner_pid']!=os.getpid():raise HTTPException(409,'This job is managed by another ORVYN process. Cancel it from the process that started it.')
    if not scheduler.cancel(id):pipeline.cancel_job(id)
    return {'status':'cancellation_requested'}

@app.post('/jobs/{id}/retry')
def retry(id:str):
    j=get('jobs',id)
    if not j:raise HTTPException(404,'Job not found')
    if j['state'] not in ('failed','interrupted','cancelled'):raise HTTPException(409,'Only stopped jobs can be resumed')
    try:
        if j['action']=='benchmark':return pipeline.launch_benchmark(j['model'])
        if j['action'] in ('editor-preview','editor-export'):
            from . import studio_render
            doc=j.get('snapshot')
            if not doc:raise HTTPException(409,'Open the editing project and render a new revision.')
            options=j.get('options',{})
            return scheduler.submit(j['project'],j['action'],lambda cancel,report,job:studio_render.render(
                doc,DATA/'studio'/doc['id']/'renders'/job['id'],cancel,report,j['action']=='editor-preview',options.get('format','mp4'),options.get('stems',False)),doc,options=options)
        if j['action'] not in ('render','image','motion'):
            raise HTTPException(409,'Reopen this operation in the editor to review its current inputs and run it again.')
        return pipeline.launch(j.get('snapshot') or get('projects',j['project']),j['action'],j.get('scene'))
    except RuntimeError as e:raise HTTPException(409,str(e))

@app.get('/models')
def models():
    manifest=json.loads((ROOT/'models/manifest.json').read_text())
    optional=ROOT/'models/optional-manifest.json'
    if optional.exists():manifest['models']+=json.loads(optional.read_text())['models']
    for m in manifest['models']:
        receipt=MODELS/m['id']/'verified.json'
        storage=ROOT/m['storage'] if m.get('storage') else MODELS/m['id']
        m['installed']=receipt.exists() and all((storage/f['name']).is_file() and (storage/f['name']).stat().st_size==f['size'] for f in m['files'])
        m['downloaded_bytes']=sum(min(f['size'],(storage/f['name']).stat().st_size) if (storage/f['name']).is_file() else min(f['size'],Path(str(storage/f['name'])+'.partial').stat().st_size) if Path(str(storage/f['name'])+'.partial').is_file() else 0 for f in m['files'])
        m['operation']=install_status.get(m['id'])
        benchmark=ROOT/'reports'/f'{m["id"]}-benchmark.json'
        m['benchmark']=read_json(benchmark) if benchmark.exists() else {'status':'not_tested'}
    return manifest

@app.post('/models/{id}/{action}')
def model_action(id:str,action:Literal['install','verify','benchmark']):
    if id not in [m['id'] for m in models()['models']]:raise HTTPException(404,'Unknown model')
    if action=='benchmark':
        if id in ('sdxl-config','musetalk-vae','musetalk-whisper','musetalk'):
            raise HTTPException(409,'This component is tested with its complete workflow. MuseTalk requires a human-face image and speech input.')
        try:return pipeline.launch_benchmark(id)
        except RuntimeError as e:raise HTTPException(409,str(e))
    for p in psutil.process_iter(['name','cmdline']):
        if p.info['name'] and p.info['name'].lower()=='python.exe' and any('download_models.py' in arg for arg in p.info['cmdline'] or []):
            raise HTTPException(409,'The initial model installer is already running. Its partial files will be resumed safely; wait for it to finish.')
    if not install_lock.acquire(False):raise HTTPException(409,'A model installation is already active')
    def run():
        import subprocess
        try:
            install_status[id]={'state':'running','action':action}
            args=[str(ROOT/'.venv/Scripts/python.exe'),str(ROOT/'scripts/download_models.py'),id]
            if id=='realesrgan':args=[str(ROOT/'.venv/Scripts/python.exe'),str(ROOT/'scripts/install_upscaler.py')]
            if action=='verify' and id!='realesrgan':args.append('--verify-only')
            log=DATA/f'install-{id}.log'
            env={**os.environ,'ORVYN_RANGE_DOWNLOAD':'1','HF_HUB_DISABLE_XET':'1'}
            with log.open('w') as f:r=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,env=env,creationflags=0x08000000)
            install_status[id]={'state':'completed' if r.returncode==0 else 'failed','detail':log.read_text(errors='replace')[-1500:]}
        except Exception as e:install_status[id]={'state':'failed','detail':str(e)}
        finally:install_lock.release()
    threading.Thread(target=run,daemon=True).start();return {'state':'started'}

@app.get('/media/{path:path}')
def media(path:str):
    try:p=safe_path(path)
    except ValueError:raise HTTPException(400,'Invalid path')
    if not p.is_file() or p.suffix.lower() not in ('.png','.jpg','.jpeg','.webp','.mp4','.mov','.mkv','.webm','.mp3','.wav','.flac','.srt','.vtt','.otio','.zip','.json'):raise HTTPException(404,'Asset not found')
    return FileResponse(p)

@app.get('/auth/status')
def auth_status():return chatgpt.status()

class SignInRequest(BaseModel):
    account:str|None=None

@app.post('/auth/start')
def signin(request:Request,body:SignInRequest):
    return chatgpt.start(str(request.base_url).rstrip('/')+'/auth/callback',body.account)

@app.get('/auth/callback')
def auth_callback(request:Request):
    try:chatgpt.callback(dict(request.query_params))
    except Exception as e:
        chatgpt.last_error=str(e) if isinstance(e,ValueError) else 'Identity validation failed; try signing in again'
        return HTMLResponse('<h2>Sign-in did not complete.</h2><p>Return to ORVYN for details. You can continue offline.</p>',status_code=400)
    return HTMLResponse('<h2>Connected to ORVYN Studio.</h2><p>You can close this tab and return to your local studio.</p>')

@app.get('/auth/models')
def auth_models():
    try:return chatgpt.models()
    except ValueError as e:raise HTTPException(400,str(e))

@app.post('/auth/signout')
def auth_signout():return chatgpt.signout()

class PlanRequest(BaseModel):
    script:str
    style:str
    model:str
    consent:bool=False

@app.post('/plan')
def plan(body:PlanRequest):
    try:return chatgpt.plan(body.script,body.style,body.model,body.consent)
    except (ValueError,requests.RequestException) as e:raise HTTPException(400,str(e))

if __name__=='__main__':
    import uvicorn
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);args=p.parse_args()
    uvicorn.run(app,host='127.0.0.1',port=args.port,access_log=False)
