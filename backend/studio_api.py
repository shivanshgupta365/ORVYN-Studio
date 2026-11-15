"""Authenticated local endpoints for the independent studio workspace."""
import copy
import json
import shutil
import time
import zipfile
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import Field
from .core import DATA, get, safe_path, read_json, write_json
from . import scheduler
from .studio_document import (Strict, ProjectDocument, Clip, EditProposal, Conflict,
    read, put, commit, restore, history, apply_operations, uid, update_proposal, conversation)
from . import studio_media, studio_render, studio_ai
from . import production
from . import studio_bundle
from . import lipsync

router = APIRouter(prefix='/studio')


class InteractionSample(Strict):
    action:str=Field(max_length=64,pattern=r'^[a-z-]+$')
    milliseconds:float=Field(ge=0,le=600000,allow_inf_nan=False)


@router.post('/performance')
def performance_sample(body:InteractionSample):
    from filelock import FileLock
    path=DATA/'interaction-performance.json'
    with FileLock(str(path)+'.lock'):
        samples=read_json(path) if path.exists() else []
        samples.append({**body.model_dump(),'time':time.time()})
        write_json(path,samples[-1000:])
    return {'recorded':True}


class CacheSettings(Strict):
    limit_gb: int = Field(ge=1,le=128)


@router.get('/cache')
def cache_status():return studio_media.cache_status()


@router.put('/cache')
def cache_settings(body:CacheSettings):
    if body.limit_gb<studio_media.cache_status()['used_gb']:raise ValueError('Choose a cache size above current usage.')
    write_json(DATA/'proxy-cache.json',body.model_dump());return studio_media.cache_status()


class LipSyncRequest(Strict):
    portrait_id:str
    audio_id:str
    crop:list[float]=Field(min_length=4,max_length=4)


@router.post('/lipsync')
def lip_sync(body:LipSyncRequest):
    if not lipsync.capability()['enabled']:raise ValueError('Lip sync is awaiting visual synchronization acceptance.')
    x1,y1,x2,y2=body.crop
    if not 0<=x1<x2<=1 or not 0<=y1<y2<=1:raise ValueError('Invalid face crop')
    return scheduler.submit('library','lipsync',lambda cancel,report,job:lipsync.generate(body.portrait_id,body.audio_id,body.crop,job,cancel,report))


class VoicePreviewRequest(Strict):
    text:str=Field(min_length=1,max_length=500)
    voice:Literal['af_heart','hf_alpha','hf_beta','hm_omega','hm_psi','qwen_ryan','qwen_serena','qwen_aiden','qwen_vivian']='af_heart'
    language:Literal['English','Hindi','Hinglish']='English'


@router.post('/voice-preview')
def voice_preview(body:VoicePreviewRequest):
    from .core import ROOT,MODELS
    if body.language!='English' and body.voice.startswith('qwen_'):raise ValueError('Choose a Kokoro Hindi voice for Hindi or Hinglish.')
    def work(cancel,report,job):
        folder=DATA/'voice-previews'/job['id'];folder.mkdir(parents=True,exist_ok=True)
        voice='hf_alpha' if body.language!='English' and body.voice=='af_heart' else body.voice
        task='qwen' if voice.startswith('qwen_') else 'kokoro';output=folder/'preview.wav'
        write_json(folder/'request.json',{'task':task,'models':str(MODELS),'output':str(output),'text':body.text,'language':body.language,'speaker':voice.removeprefix('qwen_')})
        report('Waiting to preview the voice locally',10)
        with scheduler.lease('editing','Voice pronunciation preview',cancel):
            report('Synthesizing pronunciation preview',30)
            studio_media.run([ROOT/('.venv-qwen' if task=='qwen' else '.venv-audio')/'Scripts/python.exe',ROOT/'scripts/audio_worker.py',folder/'request.json'],folder/'speech.log',cancel)
        return {'output':str(output.relative_to(DATA)),'voice':voice,'language':body.language,'metrics':read_json(str(output)+'.json')}
    return scheduler.submit('voice-preview','voice-preview',work)


class ShotPlanRequest(Strict):
    script: str = Field(min_length=3,max_length=30000)
    style: str = Field(default='Fantasy anime',max_length=100)
    duration: int = Field(default=45,ge=15,le=120)


@router.post('/film/plan')
def film_plan(body: ShotPlanRequest):
    return scheduler.submit('planning','shot-plan',lambda cancel,report,job:production.plan(body.script,body.style,cancel,report,body.duration))


@router.get('/packs')
def packs():return production.packs()


@router.get('/film/{id}/scenes/{scene}/takes')
def take_list(id: str, scene: str):return production.takes(id,scene)


class FilmReviewRequest(Strict):
    render_token:str=Field(pattern=r'^[a-f0-9]{64}$')
    index:int=Field(ge=0,le=29)
    decision:Literal['approved','rejected']
    checks:dict[str,bool]
    notes:str=Field(default='',max_length=2000)


@router.get('/film/{id}/review')
def film_review(id:str):
    from .film_review import inspect
    return inspect(id)


@router.post('/film/{id}/review')
def record_film_review(id:str,body:FilmReviewRequest):
    from .film_review import review
    return review(id,body.model_dump())


class NewProject(Strict):
    title: str = Field(default='Untitled edit', min_length=1, max_length=120)


class Transaction(Strict):
    revision: int
    operations: list[dict] = Field(min_length=1, max_length=1000)
    label: str = Field(default='Timeline edit', max_length=200)


class WordCutRequest(Strict):
    revision:int
    clip_id:str
    fingerprint:str=Field(pattern=r'^[a-f0-9]{64}$')
    first_word:int=Field(ge=0)
    last_word:int=Field(ge=0)


@router.get('/projects/{id}/clips/{clip}/words')
def transcript_words(id:str,clip:str):
    from .studio_transcript import view
    return view(read('documents',id),clip)


@router.post('/projects/{id}/word-cut')
def word_cut(id:str,body:WordCutRequest):
    from .studio_transcript import propose
    return propose(read('documents',id),body.model_dump())


class Revision(Strict):
    revision: int


class SceneEditingRequest(Revision):
    mode:Literal['whole','scene']
    min_seconds:float=Field(default=4,ge=4,le=30)
    method:Literal['detected','sections']='detected'


@router.post('/projects/{id}/scene-editing')
def scene_editing(id:str,body:SceneEditingRequest):
    from .studio_scenes import prepare
    doc=read('documents',id)
    if doc['revision']!=body.revision:raise Conflict('Project changed. Refresh before dividing it into scenes.')
    return scheduler.submit(id,'scene-editing',lambda cancel,report,job:prepare(doc,body.mode,body.min_seconds,body.method,cancel,report),doc)


class ImportRequest(Strict):
    path: str


@router.post('/bundles/import')
def import_project_bundle(body: ImportRequest):
    return scheduler.submit('library', 'bundle-import', lambda cancel,report,job:studio_bundle.import_bundle(body.path,cancel,report))


class AttachRequest(Revision):
    asset_id: str
    track: str | None = None


class RenderRequest(Strict):
    format: Literal['mp4', 'prores'] = 'mp4'
    stems: bool = False
    preview: bool = False


class ProposalRequest(Strict):
    prompt: str = Field(min_length=3, max_length=4000)
    provider: Literal['local', 'chatgpt', 'api_key'] = 'local'
    model: str = ''
    consent: bool = False
    selected_clip: str | None = None
    selected_frames: list[str] = Field(default_factory=list,max_length=6)
    shared_hash: str = ''
    task: Literal['edit','rough_cut'] = 'edit'
    asset_ids: list[str] = Field(default_factory=list,max_length=12)
    target_duration: int = Field(default=30,ge=4,le=180)


@router.get('/projects')
def projects():
    return sorted(read('documents'), key=lambda p:p['updated'], reverse=True)


@router.post('/projects')
def create(body: NewProject):
    return commit(ProjectDocument(title=body.title).model_dump(), label='Create project')


@router.get('/projects/{id}')
def project(id: str):
    return read('documents', id)


@router.put('/projects/{id}')
def replace(id: str, body: ProjectDocument):
    if body.id != id: raise ValueError('Project identifier mismatch')
    return commit(body.model_dump(), body.revision, 'Update project')


@router.post('/projects/{id}/transactions')
def transact(id: str, body: Transaction):
    doc = read('documents', id)
    if doc['revision'] != body.revision: raise Conflict('Project changed. Refresh before applying edits.')
    return commit(apply_operations(doc,body.operations),body.revision,body.label)


@router.get('/projects/{id}/history')
def revisions(id: str):
    return history(id)


class RestoreRequest(Revision):
    target_revision: int


@router.post('/projects/{id}/restore')
def restore_project(id: str, body: RestoreRequest):
    return restore(id,body.target_revision,body.revision)


@router.get('/assets')
def assets():
    return [{**a,'missing':not safe_path(a['path']).is_file()} for a in read('assets')]


@router.get('/assets/search')
def asset_search(query:str):
    from .studio_assembly import search_assets
    if len(query)>300:raise ValueError('Search must be under 300 characters')
    return search_assets(query)


@router.post('/assets/import')
def import_asset(body: ImportRequest):
    return scheduler.submit('library','import',lambda cancel,report,job:studio_media.import_media(body.path,cancel,report))


@router.post('/assets/{id}/analyze')
def analyze(id: str):
    read('assets',id)
    return scheduler.submit('library','analyze',lambda cancel,report,job:studio_media.analyze(id,cancel,report))


@router.post('/assets/{id}/relink')
def relink(id: str, body: ImportRequest):
    return studio_media.relink(id,body.path)


@router.post('/projects/{id}/assets')
def attach(id: str, body: AttachRequest):
    doc=read('documents',id);asset=read('assets',body.asset_id)
    if body.asset_id not in doc['asset_ids']:doc['asset_ids'].append(body.asset_id)
    kind='dialogue' if asset['kind']=='audio' else 'video'
    track=next((t for t in doc['timeline']['tracks'] if t['id']==body.track),None) if body.track else next(t for t in doc['timeline']['tracks'] if t['kind']==kind)
    if track is None:raise ValueError('Track not found')
    fps=doc['timeline']['fps']['numerator']/doc['timeline']['fps']['denominator']
    clip=Clip(asset_id=asset['id'],name=asset['name'],duration=max(1,int((asset['duration'] if asset['kind']!='image' else 4)*fps)),
              start=max((c['start']+c['duration'] for c in track['clips']),default=0))
    track['clips'].append(clip.model_dump())
    return commit(doc,body.revision,'Add '+asset['name'])


@router.post('/projects/{id}/render')
def render(id: str, body: RenderRequest):
    doc=read('documents',id)
    return scheduler.submit(id,'editor-preview' if body.preview else 'editor-export',
        lambda cancel,report,job:studio_render.render(doc,DATA/'studio'/id/'renders'/job['id'],cancel,report,body.preview,body.format,body.stems),doc,options=body.model_dump())


@router.post('/projects/{id}/proposals')
def propose(id: str, body: ProposalRequest):
    if body.provider!='local' and not body.consent:raise ValueError('Approve the displayed text before sending it to OpenAI')
    doc=read('documents',id)
    return scheduler.submit(id,'edit-proposal',lambda cancel,report,job:studio_ai.propose(doc,body.model_dump(),cancel,report),doc,
                            options={'request':body.model_dump(exclude={'consent','shared_hash'})})


@router.get('/projects/{id}/proposals')
def saved_proposals(id:str):
    doc=read('documents',id)
    return sorted([p for p in read('proposals') if p['project']==id and p['base_revision']==doc['revision'] and p.get('status','proposed')=='proposed'],key=lambda p:p['created'],reverse=True)[:20]


@router.get('/projects/{id}/conversation')
def editor_conversation(id:str):return conversation(id)


@router.post('/proposals/{id}/discard')
def discard_proposal(id:str):return update_proposal(id,status='discarded')


@router.post('/projects/{id}/sharing-preview')
def sharing(id: str,body: ProposalRequest):return studio_ai.sharing_preview(read('documents',id),body.model_dump())


@router.post('/projects/{id}/visual-search')
def visual_search(id: str,body: ProposalRequest):
    if body.provider!='local' and not body.consent:raise ValueError('Approve the selected content first')
    doc=read('documents',id)
    return scheduler.submit(id,'visual-search',lambda cancel,report,job:studio_ai.visual_search(doc,body.model_dump(),cancel,report),doc)


@router.get('/proposals/{id}')
def proposal(id: str):
    return read('proposals',id)


@router.post('/proposals/{id}/preview')
def preview_proposal(id: str):
    proposal=read('proposals',id);doc=read('documents',proposal['project'])
    if doc['revision']!=proposal['base_revision']:raise Conflict('Project changed. Request a new proposal.')
    if proposal.get('status','proposed')!='proposed':raise Conflict('This proposal is no longer pending.')
    candidate=apply_operations(doc,proposal['operations'])
    def work(cancel,report,job):
        result=studio_render.render(candidate,DATA/'studio'/doc['id']/'proposals'/id,cancel,report,preview=True)
        update_proposal(id,preview=result)
        return result
    return scheduler.submit(doc['id'],'proposal-preview',work,candidate)


@router.post('/proposals/{id}/apply')
def apply_proposal(id: str):
    proposal=read('proposals',id);doc=read('documents',proposal['project'])
    if doc['revision']!=proposal['base_revision']:raise Conflict('Project changed. Request and preview a new proposal.')
    if not proposal.get('preview') or not safe_path(proposal['preview']['output']).is_file():
        raise ValueError('Render and review the proposal preview before applying')
    return commit(apply_operations(doc,proposal['operations']),proposal['base_revision'],'AI: '+proposal['explanation'][:160],proposal_id=id)


@router.get('/providers')
def providers():
    return {**studio_ai.provider_status(),'lipsync':lipsync.capability()}


class KeyRequest(Strict):
    key: str = Field(max_length=1024)


@router.post('/providers/api-key')
def key(body: KeyRequest):
    studio_ai.api_key(body.key)
    return {'configured': bool(body.key)}


@router.get('/providers/{provider}/models')
def provider_models(provider: Literal['local','chatgpt','api_key']):
    return studio_ai.catalog(provider)


@router.get('/scheduler')
def scheduler_status():return scheduler.status()


class PriorityRequest(Strict):
    priority: Literal['editing','rendering']


@router.post('/scheduler')
def scheduler_priority(body: PriorityRequest):return scheduler.set_priority(body.priority)


class LibraryItem(Strict):
    id: str = Field(default_factory=uid)
    kind: Literal['character','location']
    name: str = Field(min_length=1,max_length=100)
    description: str = Field(default='',max_length=4000)
    wardrobe: str = Field(default='',max_length=2000)
    continuity: str = Field(default='',max_length=4000)
    voice: str = 'af_heart'
    references: list[str] = Field(default_factory=list,max_length=12)


@router.get('/library')
def library():return read('library')


@router.put('/library/{id}')
def library_save(id: str, body: LibraryItem):
    if body.id!=id:raise ValueError('Library identifier mismatch')
    for reference in body.references:
        if read('assets',reference)['kind']!='image':raise ValueError('Character references must be images')
    return put('library',body.model_dump())


@router.post('/from-film/{id}')
def from_film(id: str):
    film=get('projects',id)
    if not film:raise KeyError('Film not found')
    latest=read_json(DATA/'projects'/id/'latest-export.json')
    def work(cancel,report,job):
        doc=ProjectDocument(title=film['title']+' · edit',kind='film',source_project=id)
        doc.timeline.width=latest['quality']['width'];doc.timeline.height=latest['quality']['height']
        export=safe_path(latest['path']).parent
        for index,shot in enumerate(latest['quality']['scenes']):
            source=export/f'scene-{index}.mp4'
            if not source.is_file():raise ValueError('Film shot media is missing; restore or render the film again')
            asset=studio_media.import_media(source,cancel,report,{'kind':'local_ai_shot','film_project':id,'scene':shot['scene'],'generation':shot})
            if asset['id'] not in doc.asset_ids:doc.asset_ids.append(asset['id'])
            start=round(shot['start']*24);length=round(shot['duration']*24)
            doc.timeline.tracks[0].clips.append(Clip(asset_id=asset['id'],name='Shot '+str(index+1),start=start,duration=length,volume=0))
            doc.timeline.tracks[1].clips.append(Clip(asset_id=asset['id'],name='Dialogue '+str(index+1),start=start,duration=length))
        # Caption files retain the actual measured speech timings; no burned-in text.
        import re
        caption_file=export/'captions.srt'
        if caption_file.exists():
            for section in re.split(r'\r?\n\s*\r?\n',caption_file.read_text(encoding='utf-8').strip()):
                lines=section.splitlines()
                if len(lines)<3:continue
                times=re.findall(r'(\d+):(\d+):(\d+)[,.](\d+)',lines[1])
                if len(times)!=2:continue
                start,end=[int(h)*3600+int(m)*60+int(s)+int(ms)/1000 for h,m,s,ms in times]
                doc.timeline.tracks[4].clips.append(Clip(name='Caption',text='\n'.join(lines[2:]),start=round(start*24),duration=max(1,round((end-start)*24))))
        # Pick the score used by this immutable render snapshot, if recorded.
        render_info=read_json(export/'render-snapshot.json') if (export/'render-snapshot.json').exists() else {}
        score=render_info.get('music_path')
        if score and Path(score).is_file():
            music=studio_media.import_media(score,cancel,report,{'kind':'local_ai_music','film_project':id})
            doc.asset_ids.append(music['id']);doc.timeline.tracks[2].clips.append(Clip(asset_id=music['id'],name='Original score',duration=min(round(music['duration']*24),doc.timeline.frames),volume=.2,fade_in=12,fade_out=24))
        return commit(doc.model_dump(),label='Open editable film shots, dialogue and captions')
    return scheduler.submit(id,'open-in-editor',work)


@router.post('/projects/{id}/bundle')
def bundle(id: str):
    read('documents',id)
    return scheduler.submit(id,'bundle-export',lambda cancel,report,job:studio_bundle.export_bundle(id,cancel,report))


@router.post('/projects/{id}/otio')
def otio(id: str):
    doc=ProjectDocument.model_validate(read('documents',id));fps=float(doc.timeline.fps.value)
    def rational(value):return {'OTIO_SCHEMA':'RationalTime.1','value':value,'rate':fps}
    def timerange(start,duration):return {'OTIO_SCHEMA':'TimeRange.1','start_time':rational(start),'duration':rational(duration)}
    tracks=[];warnings=[]
    for track in doc.timeline.tracks:
        children=[];cursor=0
        for clip in sorted(track.clips,key=lambda c:c.start):
            if not clip.asset_id:
                warnings.append(f'{clip.name}: text graphics/captions are available in the rendered master and caption files');continue
            if clip.start<cursor: warnings.append(f'{clip.name}: overlapping clips cannot be represented in this interchange subset');continue
            if clip.start>cursor:children.append({'OTIO_SCHEMA':'Gap.1','source_range':timerange(0,clip.start-cursor),'effects':[],'markers':[]})
            asset=read('assets',clip.asset_id)
            children.append({'OTIO_SCHEMA':'Clip.2','name':clip.name,'source_range':timerange(clip.source_in*fps,clip.duration),
                'media_references':{'DEFAULT_MEDIA':{'OTIO_SCHEMA':'ExternalReference.1','target_url':safe_path(asset['path']).as_uri(),'available_range':timerange(0,asset['duration']*fps)}},
                'active_media_reference_key':'DEFAULT_MEDIA','effects':([{'OTIO_SCHEMA':'LinearTimeWarp.1','name':'Playback speed','effect_name':'LinearTimeWarp','time_scalar':clip.speed}] if clip.speed!=1 else []),'markers':[]})
            if clip.keyframes or clip.fade_in or clip.fade_out or clip.brightness or clip.contrast!=1 or clip.saturation!=1 or clip.volume!=1 or clip.fit!='contain' or clip.denoise:
                warnings.append(f'{clip.name}: transforms, transitions, colour and audio effects remain in ORVYN; use the master for exact appearance')
            cursor=clip.start+clip.duration
        tracks.append({'OTIO_SCHEMA':'Track.1','name':track.name,'kind':'Audio' if track.kind in ('dialogue','music') else 'Video','children':children,'effects':[],'markers':[]})
    output=DATA/'studio'/id/'timeline.otio'
    write_json(output,{'OTIO_SCHEMA':'Timeline.1','name':doc.title,'global_start_time':rational(0),'tracks':{'OTIO_SCHEMA':'Stack.1','children':tracks,'effects':[],'markers':[]}})
    return {'output':str(output.relative_to(DATA)),'warnings':warnings}
