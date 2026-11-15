"""Evidence-backed source selection. The model selects ranges, never file paths or code."""
import hashlib
import json
import math
from pydantic import Field
from .core import safe_path
from .studio_document import Strict, Clip, FrameRate, read, apply_operations


class AssemblyPlan(Strict):
    summary: str = Field(min_length=1, max_length=300)
    selections: list[str] = Field(min_length=1, max_length=40)


def candidates(document, request):
    if document.get('editing_mode') == 'scene':
        raise ValueError('Build a rough cut in Whole video mode, then divide it into scenes.')
    ids = request.get('asset_ids') or document['asset_ids']
    if not ids or len(ids) > 12 or len(set(ids)) != len(ids):
        raise ValueError('Choose one to twelve different source videos for the rough cut.')
    result = []
    for id in ids:
        asset = read('assets', id)
        if asset['kind'] != 'video' or not safe_path(asset['path']).is_file():
            raise ValueError('Rough cuts require available original video files.')
        if not asset.get('scenes'):
            raise ValueError('Analyze each selected video first to measure its scene boundaries and transcript.')
        # Group complete detected shots; split long shots at measured utterance ends.
        boundaries = sorted({0., asset['duration'], *[float(s['end']) for s in asset['scenes']],
                             *[float(s['end']) for s in asset['transcript']]})
        start = 0.
        windows = []
        while start < asset['duration'] - .04:
            end = next((t for t in boundaries if t >= start + 4 and t <= start + 12),
                       min(start + 8, asset['duration']))
            if asset['duration'] - end < 4:
                end = asset['duration']
            windows.append((start, end))
            start = end
        # Bounded and spread throughout each source, rather than just the first minutes.
        limit = max(1, 24 // len(ids))
        if len(windows) > limit:
            windows = [windows[round(i * (len(windows)-1) / max(1,limit-1))] for i in range(limit)]
        for start, end in windows:
            fingerprint = hashlib.sha256(json.dumps([id, asset['sha256'], start, end]).encode()).hexdigest()[:20]
            transcript = ' '.join(s['text'].strip() for s in asset['transcript']
                                  if s['start'] < end and s['end'] > start)[:240]
            result.append(dict(id=fingerprint, asset_id=id, name=asset['name'][:96], start=start, end=end,
                               transcript=transcript, evidence='measured transcript' if transcript else 'scene timing and filename only'))
    if not result:
        raise ValueError('No usable source ranges were found.')
    return result


def operations(document, plan, available, target_duration):
    by_id = {c['id']: c for c in available}
    if len(set(plan.selections)) != len(plan.selections):
        raise ValueError('The rough cut repeated a source range. Request a revised proposal.')
    if any(id not in by_id for id in plan.selections):
        raise ValueError('The assistant selected footage outside the reviewed sources.')
    fps = float(FrameRate.model_validate(document['timeline']['fps']).value)
    tracks = document['timeline']['tracks']
    picture = next((t for t in tracks if t['kind']=='video' and not t['muted']), None)
    dialogue = next((t for t in tracks if t['kind']=='dialogue' and not t['muted']), None)
    if picture is None or dialogue is None:
        raise ValueError('Enable a picture and dialogue track before assembling footage.')
    cursor = max((c['start']+c['duration'] for t in tracks for c in t['clips']), default=0)
    initial = cursor
    result = []
    attached = set(document['asset_ids'])
    for id in plan.selections:
        source = by_id[id]; asset = read('assets',source['asset_id'])
        length = math.floor((source['end']-source['start'])*fps + 1e-7)
        if length < 1:
            raise ValueError('Selected footage has no complete frames.')
        if source['asset_id'] not in attached:
            result.append(dict(type='attach_asset',asset_id=source['asset_id']))
            attached.add(source['asset_id'])
        clip = Clip(asset_id=source['asset_id'],name=source['name'],source_in=source['start'],
                    start=cursor,duration=length,volume=0)
        result.append(dict(type='add_clip',track=picture['id'],clip=clip.model_dump()))
        if asset['has_audio']:
            audio = Clip(**{**clip.model_dump(exclude={'id'}),'volume':1})
            result.append(dict(type='add_clip',track=dialogue['id'],clip=audio.model_dump()))
        cursor += length
    if (cursor-initial)/fps > target_duration + 1/fps:
        raise ValueError('The proposed rough cut exceeds the requested length. Ask for fewer source ranges.')
    apply_operations(document,result)
    return result


def search_assets(query):
    """Literal, local search with source timestamps; no invented visual matches."""
    terms = query.casefold().split()
    if not terms:
        return []
    hits = []
    for asset in read('assets'):
        if all(t in asset['name'].casefold() for t in terms):
            hits.append(dict(asset_id=asset['id'],name=asset['name'],start=0,text=asset['name'],kind='filename'))
        for segment in asset['transcript']:
            if all(t in segment['text'].casefold() for t in terms):
                hits.append(dict(asset_id=asset['id'],name=asset['name'],start=segment['start'],
                                 end=segment['end'],text=segment['text'],kind='transcript'))
    return hits[:100]
