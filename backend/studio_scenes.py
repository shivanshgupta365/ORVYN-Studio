"""Non-destructive whole-video and minimum-duration scene editing."""
import math,re
from .core import DATA,ffmpeg,safe_path
from .studio_document import read,put,apply_operations,commit
from .studio_media import run
from .scheduler import cpu_lease


def detect(asset,cancel,report):
    if asset['scenes']:return asset
    report('Finding scene changes in '+asset['name'],20)
    log=DATA/'library'/asset['sha256']/'scene-editing.log'
    with cpu_lease('Scene detection',cancel):
        run([ffmpeg(),'-hide_banner','-i',safe_path(asset.get('proxy') or asset['path']),'-vf',"select='gt(scene,0.30)',showinfo",'-an','-threads','2','-f','null','-'],log,cancel)
    times=sorted({0.,*[float(t) for t in re.findall(r'pts_time:([\d.]+)',log.read_text(errors='replace')) if float(t)<asset['duration']]})
    asset['scenes']=[{'start':t,'end':times[i+1] if i+1<len(times) else asset['duration']} for i,t in enumerate(times)]
    return put('assets',asset)


def boundaries(clip,asset,fps,minimum,method):
    size=math.ceil(minimum*fps);length=clip['duration']
    if method=='sections':candidates=range(size,length,size)
    else:candidates=sorted({round((s['start']-clip['source_in'])/clip['speed']*fps) for s in asset['scenes']})
    points=[];last=0
    for frame in candidates:
        if frame-last>=size and length-frame>=size:points.append(frame);last=frame
    return points


def prepare(document,mode,minimum,method,cancel,report):
    if mode=='whole':
        return commit({**document,'editing_mode':'whole'},document['revision'],'Whole-video editing')
    fps=document['timeline']['fps']['numerator']/document['timeline']['fps']['denominator'];operations=[];split_ids=set()
    for track in document['timeline']['tracks']:
        if track['kind']!='video':continue
        for clip in track['clips']:
            asset=read('assets',clip['asset_id'])
            if asset['kind']!='video':continue
            if method=='detected':asset=detect(asset,cancel,report)
            cuts=boundaries(clip,asset,fps,minimum,method)
            if cuts and clip['keyframes']:raise ValueError('Remove transform keyframes before dividing this clip into scenes.')
            operations.extend({'type':'split_clip','id':clip['id'],'frame':clip['start']+cut} for cut in reversed(cuts))
    report('Saving editable scenes as one undoable change',90)
    updated=apply_operations(document,operations) if operations else document
    updated={**updated,'editing_mode':'scene','scene_min_seconds':minimum}
    return commit(updated,document['revision'],f'Scene editing · minimum {minimum:g}s')


def scoped_operations(document,request,operations):
    if document.get('editing_mode','whole')!='scene':return operations
    scene=next((c for t in document['timeline']['tracks'] if t['kind']=='video' for c in t['clips'] if c['id']==request.get('selected_clip')),None)
    if scene is None:raise ValueError('Select a scene before asking for a scene edit.')
    start,end=scene['start'],scene['start']+scene['duration'];linked=[]
    for op in operations:
        kind=op['type']
        if kind in ('update_clip','delete_clip','split_clip'):
            if op['id']!=scene['id']:raise ValueError('The proposal changed another scene. Nothing was applied.')
            if kind=='delete_clip':op.clear();op.update(type='remove_range',start=start,end=end)
            if kind=='update_clip':
                changes=op['changes']
                if 'start' in changes and changes['start']!=start:raise ValueError('Use Whole video mode to rearrange scenes.')
        elif kind=='add_clip':
            clip=op['clip']
            if not start<=clip['start']<clip['start']+clip['duration']<=end:raise ValueError('The proposed graphic or caption extends outside the selected scene.')
        elif kind=='remove_range':
            if not start<=op['start']<op['end']<=end:raise ValueError('The proposed removal extends outside the selected scene.')
        else:raise ValueError('Choose Whole video mode for changes to the canvas, tracks or overall audio mix.')
    return operations+linked
