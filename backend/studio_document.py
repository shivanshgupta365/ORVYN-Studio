"""Versioned editing documents. Originals are immutable; every change is a transaction."""
import copy
import json
import time
import uuid
from fractions import Fraction
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from .core import DB, DATA, write_json


def uid():
    return uuid.uuid4().hex


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class FrameRate(Strict):
    numerator: int = Field(default=24, ge=1, le=120000)
    denominator: int = Field(default=1, ge=1, le=1001)

    @property
    def value(self):
        return Fraction(self.numerator, self.denominator)


class Keyframe(Strict):
    frame: int = Field(ge=0)
    x: float = Field(default=0, ge=-1, le=1)
    y: float = Field(default=0, ge=-1, le=1)
    scale: float = Field(default=1, ge=1, le=4)


class Clip(Strict):
    id: str = Field(default_factory=uid, pattern=r'^[\w-]{1,64}$')
    asset_id: str | None = None
    sync_group: str | None = Field(default=None,pattern=r'^[\w-]{0,64}$')
    name: str = Field(default='Clip', max_length=200)
    start: int = Field(default=0, ge=0, le=10_368_000)
    duration: int = Field(default=96, ge=1, le=10_368_000)
    source_in: float = Field(default=0, ge=0)
    speed: float = Field(default=1, ge=.25, le=4)
    volume: float = Field(default=1, ge=0, le=4)
    denoise: bool = False
    fit: Literal['contain', 'cover'] = 'contain'
    x: float = Field(default=0, ge=-1, le=1)
    y: float = Field(default=0, ge=-1, le=1)
    scale: float = Field(default=1, ge=1, le=4)
    brightness: float = Field(default=0, ge=-1, le=1)
    contrast: float = Field(default=1, ge=0, le=3)
    saturation: float = Field(default=1, ge=0, le=3)
    fade_in: int = Field(default=0, ge=0)
    fade_out: int = Field(default=0, ge=0)
    text: str = Field(default='', max_length=4000)
    color: str = Field(default='#f1eee5', pattern=r'^#[0-9a-fA-F]{6}$')
    font_size: int = Field(default=42, ge=12, le=240)
    font_family: Literal['sans','serif','mono'] = 'sans'
    shape: Literal['text','rectangle','ellipse'] = 'text'
    shape_width: float = Field(default=.7,ge=.01,le=1)
    shape_height: float = Field(default=.2,ge=.01,le=1)
    opacity: float = Field(default=1,ge=0,le=1)
    animation: Literal['none','rise','slide'] = 'none'
    keyframes: list[Keyframe] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def timings(self):
        if self.fade_in + self.fade_out > self.duration:
            raise ValueError('Fades exceed clip duration')
        if any(k.frame >= self.duration for k in self.keyframes):
            raise ValueError('Keyframe lies outside clip')
        if len({k.frame for k in self.keyframes}) != len(self.keyframes):
            raise ValueError('Duplicate keyframe time')
        return self


class Track(Strict):
    id: str = Field(default_factory=uid)
    name: str = Field(max_length=100)
    kind: Literal['video', 'dialogue', 'music', 'graphics', 'caption']
    muted: bool = False
    clips: list[Clip] = Field(default_factory=list, max_length=1000)


class Timeline(Strict):
    fps: FrameRate = Field(default_factory=FrameRate)
    width: int = Field(default=1280, ge=128, le=3840, multiple_of=2)
    height: int = Field(default=720, ge=128, le=3840, multiple_of=2)
    duck_music: bool = True
    normalize_audio: bool = True
    tracks: list[Track] = Field(default_factory=lambda: [
        Track(id='video', name='Picture', kind='video'),
        Track(id='dialogue', name='Dialogue', kind='dialogue'),
        Track(id='music', name='Music', kind='music'),
        Track(id='graphics', name='Titles', kind='graphics'),
        Track(id='caption', name='Captions', kind='caption')], max_length=32)

    @model_validator(mode='after')
    def identifiers(self):
        ids = [c.id for t in self.tracks for c in t.clips]
        if len(ids) != len(set(ids)) or len({t.id for t in self.tracks}) != len(self.tracks):
            raise ValueError('Track and clip identifiers must be unique')
        # Migrate only unambiguous, exactly aligned picture/original-sound pairs.
        # Empty string is an explicit user unlink and must survive future validation.
        pictures=[c for t in self.tracks if t.kind=='video' for c in t.clips]
        sounds=[c for t in self.tracks if t.kind=='dialogue' for c in t.clips]
        def aligned(a,b):return a.asset_id and a.asset_id==b.asset_id and all(getattr(a,k)==getattr(b,k) for k in ('start','duration','source_in','speed'))
        for picture in pictures:
            matches=[c for c in sounds if c.sync_group is None and aligned(c,picture)]
            if picture.sync_group is None and len(matches)==1 and sum(bool(aligned(p,matches[0])) for p in pictures)==1:
                sound=matches[0]
                group=uuid.uuid5(uuid.NAMESPACE_URL,'|'.join(sorted([picture.id,sound.id]))).hex
                picture.sync_group=sound.sync_group=group
        groups={c.sync_group for t in self.tracks for c in t.clips if c.sync_group}
        for group in groups:
            members=[(t.kind,c) for t in self.tracks for c in t.clips if c.sync_group==group]
            if len(members)!=2 or {k for k,c in members}!={'video','dialogue'} or not aligned(members[0][1],members[1][1]):
                raise ValueError('Linked picture and original sound must remain an aligned pair. Unlink them before independent timing edits.')
        return self

    @property
    def frames(self):
        return max((c.start + c.duration for t in self.tracks for c in t.clips), default=0)


class ProjectDocument(Strict):
    schema_version: Literal[2] = 2
    id: str = Field(default_factory=uid, pattern=r'^[\w-]{1,64}$')
    kind: Literal['film', 'edit'] = 'edit'
    title: str = Field(default='Untitled edit', min_length=1, max_length=120)
    revision: int = Field(default=0, ge=0)
    created: float = Field(default_factory=time.time)
    updated: float = Field(default_factory=time.time)
    source_project: str | None = None
    timeline: Timeline = Field(default_factory=Timeline)
    asset_ids: list[str] = Field(default_factory=list)
    provider: Literal['local', 'chatgpt', 'api_key'] = 'local'
    editing_mode: Literal['whole','scene'] = 'whole'
    scene_min_seconds: float = Field(default=4,ge=4,le=30)


class Asset(Strict):
    id: str = Field(default_factory=uid)
    name: str
    path: str
    original_name: str
    sha256: str
    size: int
    kind: Literal['video', 'audio', 'image']
    duration: float = 0
    width: int = 0
    height: int = 0
    fps: str = '0/1'
    has_audio: bool = False
    proxy: str | None = None
    waveform: list[float] = Field(default_factory=list)
    transcript: list[dict] = Field(default_factory=list)
    scenes: list[dict] = Field(default_factory=list)
    stills: list[dict] = Field(default_factory=list)
    provenance: dict = Field(default_factory=dict)


class EditProposal(Strict):
    id: str = Field(default_factory=uid)
    project: str
    base_revision: int
    provider: Literal['local', 'chatgpt', 'api_key']
    explanation: str
    operations: list[dict] = Field(min_length=1, max_length=1000)
    shared_content: dict = Field(default_factory=dict)
    created: float = Field(default_factory=time.time)
    status: Literal['proposed','applied','discarded'] = 'proposed'
    applied_revision: int | None = None


class Conflict(ValueError):
    pass


def initialize():
    with DB.begin() as c:
        for name in ('studio_documents', 'studio_assets', 'studio_proposals', 'studio_library'):
            c.execute(text(f'CREATE TABLE IF NOT EXISTS {name} (id TEXT PRIMARY KEY, body TEXT NOT NULL)'))
        c.execute(text('CREATE TABLE IF NOT EXISTS studio_history (project TEXT, revision INTEGER, body TEXT NOT NULL, label TEXT, PRIMARY KEY(project, revision))'))


initialize()
TABLES = {'documents', 'assets', 'proposals', 'library'}


def read(kind, id=None):
    if kind not in TABLES:
        raise ValueError('Invalid collection')
    with DB.connect() as c:
        if id is None:
            return [json.loads(row[0]) for row in c.execute(text(f'SELECT body FROM studio_{kind}'))]
        row = c.execute(text(f'SELECT body FROM studio_{kind} WHERE id=:id'), {'id': id}).first()
    if row is None:
        raise KeyError('Item not found')
    return json.loads(row[0])


def put(kind, item):
    if kind not in TABLES or kind == 'documents':
        raise ValueError('Documents require a revision transaction')
    with DB.begin() as c:
        c.execute(text(f'INSERT OR REPLACE INTO studio_{kind} VALUES (:id, :body)'),
                  {'id': item['id'], 'body': json.dumps(item)})
    return item


def validate_assets(doc):
    assets = {a: Asset.model_validate(read('assets', a)) for a in doc.asset_ids}
    fps = float(doc.timeline.fps.value)
    for track in doc.timeline.tracks:
        for clip in track.clips:
            if clip.asset_id:
                if clip.asset_id not in assets:
                    raise ValueError('Clip refers to an asset outside this project')
                a = assets[clip.asset_id]
                if doc.editing_mode=='scene' and track.kind=='video' and clip.duration/fps+1e-8<doc.scene_min_seconds and a.duration>=doc.scene_min_seconds:
                    raise ValueError(f'Scene mode keeps shots at least {doc.scene_min_seconds:g} seconds. Lengthen this shot or switch to Whole video mode.')
                if a.kind != 'image' and clip.source_in + clip.duration / fps * clip.speed > a.duration + 1 / fps:
                    raise ValueError('Clip extends beyond the source media')
                if track.kind in ('music', 'dialogue') and not a.has_audio:
                    raise ValueError('Audio track needs a source containing audio')
            elif track.kind not in ('graphics', 'caption'):
                raise ValueError('Media clips must reference an imported asset')


def commit(value, expected=None, label='Edit', proposal_id=None):
    doc = ProjectDocument.model_validate(value)
    validate_assets(doc)
    with DB.begin() as c:
        # A write transaction serializes revision checks across processes.
        c.execute(text('BEGIN IMMEDIATE'))
        row = c.execute(text('SELECT body FROM studio_documents WHERE id=:id'), {'id': doc.id}).first()
        old = json.loads(row[0]) if row else None
        if old and expected != old['revision']:
            raise Conflict('Project changed. Refresh before applying this edit.')
        if not old and expected is not None:
            raise Conflict('Project no longer exists')
        doc.revision = old['revision'] + 1 if old else 0
        if proposal_id:
            row = c.execute(text('SELECT body FROM studio_proposals WHERE id=:id'), {'id':proposal_id}).first()
            proposal = json.loads(row[0]) if row else None
            if not proposal or proposal['project']!=doc.id or proposal['base_revision']!=expected or proposal.get('status','proposed')!='proposed':
                raise Conflict('This proposal is no longer available to apply.')
            proposal.update(status='applied',applied_revision=doc.revision)
            c.execute(text('UPDATE studio_proposals SET body=:body WHERE id=:id'), {'id':proposal_id,'body':json.dumps(proposal)})
        doc.updated = time.time()
        body = doc.model_dump_json()
        c.execute(text('INSERT OR REPLACE INTO studio_documents VALUES (:id,:body)'), {'id': doc.id, 'body': body})
        c.execute(text('INSERT INTO studio_history VALUES (:id,:revision,:body,:label)'),
                  {'id': doc.id, 'revision': doc.revision, 'body': body, 'label': label})
    directory = DATA / 'studio' / doc.id; directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / 'project.json', doc.model_dump())
    # Rotating readable snapshots complement SQLite's complete revision journal.
    write_json(directory / f'backup-{doc.revision % 10}.json', doc.model_dump())
    return doc.model_dump()


def history(id):
    with DB.connect() as c:
        return [dict(revision=r[0], label=r[1]) for r in c.execute(text(
            'SELECT revision,label FROM studio_history WHERE project=:id ORDER BY revision DESC'), {'id': id})]


def update_proposal(id, **changes):
    with DB.begin() as c:
        c.execute(text('BEGIN IMMEDIATE'))
        row=c.execute(text('SELECT body FROM studio_proposals WHERE id=:id'),{'id':id}).first()
        if not row:raise KeyError('Proposal not found')
        value=json.loads(row[0])
        if value.get('status','proposed')!='proposed':raise Conflict('This proposal has already been applied or discarded.')
        value.update(changes)
        c.execute(text('UPDATE studio_proposals SET body=:body WHERE id=:id'),{'id':id,'body':json.dumps(value)})
    return value


def conversation(id):
    doc=read('documents',id)
    proposals=sorted([p for p in read('proposals') if p['project']==id],key=lambda p:p['created'])[-100:]
    messages=[dict(id=p['id'],prompt=p.get('shared_content',{}).get('payload',{}).get('instruction',''),
                 explanation=p['explanation'],provider=p['provider'],created=p['created'],
                 base_revision=p['base_revision'],applied_revision=p.get('applied_revision'),
                 status=p.get('status','proposed') if p.get('status','proposed')!='proposed' or p['base_revision']==doc['revision'] else 'stale')
            for p in proposals]
    from .core import records
    for job in records('jobs'):
        request=job.get('options',{}).get('request')
        if job['project']==id and job.get('action')=='edit-proposal' and job['state']!='completed' and request:
            messages.append(dict(id=job['id'],prompt=request['prompt'],explanation=job['message'],provider=request['provider'],
                                 created=job['created'],base_revision=job.get('snapshot',{}).get('revision'),
                                 applied_revision=None,status=job['state']))
    return sorted(messages,key=lambda m:m['created'])[-100:]


def restore(id, revision, expected):
    with DB.connect() as c:
        row = c.execute(text('SELECT body FROM studio_history WHERE project=:id AND revision=:revision'),
                        {'id': id, 'revision': revision}).first()
    if row is None:
        raise ValueError('Saved revision not found')
    return commit(json.loads(row[0]), expected, f'Restore revision {revision}')


def apply_operations(document, operations):
    doc = ProjectDocument.model_validate(copy.deepcopy(document)).model_dump()
    for op in operations:
        kind = op.get('type')
        tracks = doc['timeline']['tracks']
        if kind == 'attach_asset':
            asset=read('assets',op['asset_id'])
            if asset['id'] not in doc['asset_ids']:doc['asset_ids'].append(asset['id'])
        elif kind == 'canvas':
            for field in ('width', 'height', 'duck_music', 'normalize_audio'):
                if field in op:
                    doc['timeline'][field] = op[field]
        elif kind == 'add_clip':
            track = next((t for t in tracks if t['id'] == op.get('track')), None)
            if track is None:
                raise ValueError('Track not found')
            track['clips'].append(Clip.model_validate(op['clip']).model_dump())
        elif kind == 'add_track':
            tracks.append(Track.model_validate(op['track']).model_dump())
        elif kind == 'remove_range':
            start,end=int(op['start']),int(op['end'])
            if not 0<=start<end:raise ValueError('Removal interval must be positive')
            removed=end-start;fps=float(FrameRate.model_validate(doc['timeline']['fps']).value)
            for track in tracks:
                kept=[]
                for clip in track['clips']:
                    left,right=clip['start'],clip['start']+clip['duration']
                    if right<=start:kept.append(clip);continue
                    if left>=end:
                        clip['start']-=removed;kept.append(clip);continue
                    if clip['keyframes']:raise ValueError('Remove transform keyframes before cutting a range across this clip')
                    if left<start:
                        first=copy.deepcopy(clip);first.update(duration=start-left,fade_out=0,fade_in=min(clip['fade_in'],start-left));kept.append(first)
                    if right>end:
                        second=copy.deepcopy(clip);second.update(id=uid() if left<start else clip['id'],start=max(left,end)-removed,
                            source_in=clip['source_in']+(max(left,end)-left)/fps*clip['speed'],duration=right-max(left,end),
                            fade_in=0,fade_out=min(clip['fade_out'],right-max(left,end)))
                        if left<start and clip.get('sync_group'):
                            second['sync_group']=uuid.uuid5(uuid.NAMESPACE_URL,f"{clip['sync_group']}:{start}:{end}:right").hex
                        kept.append(second)
                track['clips']=kept
        elif kind in ('update_clip', 'delete_clip', 'split_clip'):
            track = next((t for t in tracks if any(c['id'] == op.get('id') for c in t['clips'])), None)
            if track is None:
                raise ValueError('Clip not found')
            clip = next(c for c in track['clips'] if c['id'] == op['id'])
            peers=[(t,c) for t in tracks for c in t['clips'] if c['id']!=clip['id'] and clip.get('sync_group') and c.get('sync_group')==clip['sync_group']]
            if kind == 'update_clip':
                if 'id' in op.get('changes', {}):
                    raise ValueError('Clip identity cannot be changed')
                shared={k:v for k,v in op['changes'].items() if k in ('start','duration','source_in','speed','sync_group')}
                for _,other in peers:other.update(shared)
                changes=dict(op['changes'])
                # Imported footage stores its original sound on a dialogue clip.
                # Sound controls on the picture must address that audible copy,
                # without enabling a second copy of the source audio.
                if track['kind']=='video' and peers:
                    sound=next((c for t,c in peers if t['kind']=='dialogue'),None)
                    if sound is not None:
                        for field in ('volume','denoise'):
                            if field in changes:sound[field]=changes.pop(field)
                clip.update(changes)
            elif kind == 'delete_clip':
                track['clips'].remove(clip)
                for t,other in peers:t['clips'].remove(other)
                if op.get('ripple'):
                    for t in tracks:
                        for other in t['clips']:
                            if other['start'] >= clip['start'] + clip['duration']:
                                other['start'] -= clip['duration']
            else:
                frame = int(op['frame']) - clip['start']
                if not 0 < frame < clip['duration']:
                    raise ValueError('Split must fall inside the selected clip')
                if any(c['keyframes'] for c in [clip]+[c for _,c in peers]):
                    raise ValueError('Remove transform keyframes before splitting this clip')
                group=uid() if clip.get('sync_group') else clip.get('sync_group')
                for target,item in [(track,clip)]+peers:
                    second = copy.deepcopy(item)
                    second.update(id=uid(), sync_group=group,start=item['start'] + frame, duration=item['duration'] - frame,
                                  source_in=item['source_in'] + frame / float(FrameRate.model_validate(doc['timeline']['fps']).value) * item['speed'], fade_in=0)
                    second['fade_out'] = min(second['fade_out'], second['duration'])
                    item.update(duration=frame, fade_out=0, fade_in=min(item['fade_in'], frame))
                    target['clips'].append(second)
        else:
            raise ValueError('Unsupported edit operation')
    validated = ProjectDocument.model_validate(doc)
    validate_assets(validated)
    return validated.model_dump()
