import json
import os
import shutil
import subprocess
import time
from pathlib import Path
import psutil
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from typing import Literal
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get('ORVYN_DATA', ROOT/'data')).resolve()
MODELS = Path(os.environ.get('ORVYN_MODELS', ROOT/'models/cache')).resolve()
DATA.mkdir(parents=True,exist_ok=True)
DB = create_engine(f'sqlite:///{DATA / "orvyn.db"}', connect_args={'check_same_thread':False})
with DB.begin() as c:
    c.execute(text('PRAGMA journal_mode=WAL'))
    c.execute(text('CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, body TEXT NOT NULL, updated REAL NOT NULL)'))
    c.execute(text('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, project TEXT NOT NULL, body TEXT NOT NULL, updated REAL NOT NULL)'))

class Scene(BaseModel):
    model_config = ConfigDict(extra='forbid',str_strip_whitespace=True)
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    prompt: str = Field(min_length=3,max_length=4000)
    motion: str = Field(default='Gentle natural movement, subtle camera push in.',max_length=2000)
    narration: str = Field(default='',max_length=2000)
    duration: float = Field(default=4.5,ge=1,le=30)
    seed: int = Field(default=42,ge=0,le=2**53-1)
    reference: str | None = None
    locked: bool = False
    video_engine: Literal['project','wan22','ltx'] = 'project'

class Project(BaseModel):
    model_config = ConfigDict(extra='forbid',str_strip_whitespace=True)
    title: str = Field(min_length=1,max_length=120)
    script: str = Field(min_length=3,max_length=30000)
    style: str = Field(default='Fantasy anime',max_length=100)
    camera_preset: str = Field(default='auto',max_length=40)
    enhance: bool = False
    music: bool = False
    video_engine: Literal['wan22','ltx'] = 'wan22'
    aspect: Literal['9:16','16:9','1:1'] = '9:16'
    mode: Literal['hybrid','cinema','storyboard'] = 'hybrid'
    language: Literal['English'] = 'English'
    voice: Literal['af_heart','qwen_ryan','qwen_serena','qwen_aiden','qwen_vivian'] = 'af_heart'
    scenes: list[Scene] = Field(min_length=1,max_length=30)

    @model_validator(mode='after')
    def unique_scenes(self):
        if len({s.id for s in self.scenes})!=len(self.scenes):raise ValueError('Scene identifiers must be unique')
        return self

def write_json(path, value):
    import uuid
    path=Path(path)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temporary.write_text(json.dumps(value,indent=2),encoding='utf-8')
    for attempt in range(6):
        try:
            os.replace(temporary,path)
            return
        except PermissionError:
            if attempt==5:raise
            time.sleep(.05*(attempt+1))

def read_json(path):
    """Allow a short Windows sharing lock while an atomic report is published."""
    for attempt in range(6):
        try:return json.loads(Path(path).read_text(encoding='utf-8'))
        except PermissionError:
            if attempt==5:raise
            time.sleep(.05*(attempt+1))

def save(table, id, body, project=''):
    if table not in ('projects','jobs'): raise ValueError('Invalid table')
    with DB.begin() as c:
        if table=='projects': c.execute(text('INSERT OR REPLACE INTO projects VALUES (:id,:body,:updated)'),dict(id=id,body=json.dumps(body),updated=time.time()))
        else: c.execute(text('INSERT OR REPLACE INTO jobs VALUES (:id,:project,:body,:updated)'),dict(id=id,project=project,body=json.dumps(body),updated=time.time()))
    if table=='projects':
        folder=DATA/'projects'/id;folder.mkdir(parents=True,exist_ok=True)
        temporary=folder/'project.json.tmp';temporary.write_text(json.dumps({'schema_version':1,**body},indent=2),encoding='utf-8');os.replace(temporary,folder/'project.json')

def records(table):
    if table not in ('projects','jobs'): raise ValueError('Invalid table')
    with DB.connect() as c: return [json.loads(row[0]) for row in c.execute(text(f'SELECT body FROM {table} ORDER BY updated DESC'))]

def get(table,id):
    return next((x for x in records(table) if x['id']==id),None)

def safe_path(relative):
    path=(DATA/relative).resolve()
    if not path.is_relative_to(DATA): raise ValueError('Path escapes project storage')
    return path

def ffmpeg(name='ffmpeg'):
    found=shutil.which(name) or next((str(p) for p in (ROOT/'runtime/ffmpeg').glob(f'*/bin/{name}.exe')),None)
    if not found: raise RuntimeError(f'{name} missing; run the installer')
    return found

def resources():
    mem=psutil.virtual_memory(); disk=shutil.disk_usage(DATA)
    gpu={}
    try:
        line=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],text=True,creationflags=0x08000000,timeout=5).strip().splitlines()[0]
        n,total,used,util=[s.strip() for s in line.split(',')]
        gpu=dict(name=n,total_mb=int(total),used_mb=int(used),utilization=int(util))
    except (OSError,subprocess.SubprocessError,ValueError): pass
    return dict(ram_total_gb=round(mem.total/1024**3,2),ram_used_gb=round(mem.used/1024**3,2),ram_available_gb=round(mem.available/1024**3,2),disk_free_gb=round(disk.free/1024**3,2),gpu=gpu)

def require_resources(gpu=False):
    r=resources()
    if r['disk_free_gb']<10: raise RuntimeError('Less than 10 GiB disk space available')
    if r['ram_available_gb']<2: raise RuntimeError('Less than 2 GiB RAM available; close other applications and retry')
    if gpu and (not r['gpu'] or r['gpu']['total_mb']-r['gpu']['used_mb']<3500): raise RuntimeError('At least 3.5 GiB free NVIDIA VRAM required; close GPU applications')
    return r
