"""Human visual acceptance tied to immutable rendered shot bytes."""
import hashlib
import json
import time
from filelock import FileLock
from .core import DATA,get,safe_path,read_json,write_json
from .studio_document import Conflict

CHECKS=('action','identity','continuity','pacing','sound')


def digest(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(8*1024**2),b''):value.update(chunk)
    return value.hexdigest()


def inspect(project_id):
    if not get('projects',project_id):raise KeyError('Film not found')
    folder=safe_path('projects/'+project_id)
    latest=read_json(folder/'latest-export.json')
    export=safe_path(latest['path']).parent
    if not export.is_relative_to(folder/'exports'):raise ValueError('Invalid film render location')
    quality=read_json(export/'quality.json')
    snapshot=read_json(export/'render-snapshot.json')
    shots=[]
    for i,shot in enumerate(quality['scenes']):
        path=export/f'scene-{i}.mp4'
        recorded=shot.get('sha256') or shot.get('review',{}).get('sha256')
        checksum=digest(path)
        if recorded and checksum!=recorded:raise ValueError('A rendered shot changed after export. Render again before review.')
        source=safe_path(shot['source'])
        inspection=read_json(source/'motion-inspection.json') if (source/'motion-inspection.json').exists() else {}
        shots.append({'index':i,'scene':shot['scene'],'path':str(path.relative_to(DATA)),'sha256':checksum,
                      'duration':shot['duration'],'kind':shot['kind'],'near_static':inspection.get('near_static'),
                      'direction':next((s.get('motion','') for s in snapshot['scenes'] if s['id']==shot['scene']),''),
                      'review':shot.get('review')})
    token=hashlib.sha256(json.dumps([latest['path'],[s['sha256'] for s in shots]],sort_keys=True).encode()).hexdigest()
    return {'render_token':token,'path':latest['path'],'motion_timing':quality.get('motion_timing','legacy_fit'),
            'status':quality.get('review_status','pending'),'shots':shots}


def review(project_id,request):
    folder=safe_path('projects/'+project_id)
    with FileLock(str(folder/'render-review.lock')):
        current=inspect(project_id)
        if current['render_token']!=request['render_token']:raise Conflict('The render changed. Open and review the new version.')
        index=request['index']
        if not 0<=index<len(current['shots']):raise ValueError('Shot not found')
        approved=request['decision']=='approved'
        if approved:
            if current['motion_timing']!='native':raise ValueError('Legacy retimed/still drafts cannot pass native-animation acceptance. Generate full-length motion first.')
            if current['shots'][index]['kind']!='AI motion at native 24 fps':raise ValueError('Storyboard stills cannot be approved as generated animation.')
            if current['shots'][index]['near_static']:raise ValueError('This take was flagged as near-static. Generate a new motion take before animation approval.')
            if not all(request['checks'].get(key) is True for key in CHECKS):raise ValueError('Review every visual and sound check before approving.')
        export=safe_path(current['path']).parent
        quality=read_json(export/'quality.json')
        quality['scenes'][index]['review']={'decision':request['decision'],'checks':request['checks'],
            'notes':request['notes'],'sha256':current['shots'][index]['sha256'],'reviewed_at':time.time(),
            'method':'desktop reviewer confirmation'}
        all_approved=all(s.get('review',{}).get('decision')=='approved' for s in quality['scenes'])
        quality['animation_ready']=bool(all_approved and quality.get('motion_timing')=='native' and
                                       all(s['kind']=='AI motion at native 24 fps' for s in quality['scenes']))
        quality['review_status']='approved' if quality['animation_ready'] else 'needs_correction' if any(s.get('review',{}).get('decision')=='rejected' for s in quality['scenes']) else 'pending'
        write_json(export/'quality.json',quality)
        write_json(folder/'latest-export.json',{'path':current['path'],'quality':quality})
    return inspect(project_id)
