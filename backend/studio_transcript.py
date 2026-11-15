"""Word-timed dialogue edits derived only from measured local transcription."""
import hashlib
import json
import math
import re
from .studio_document import read,EditProposal,put,apply_operations,Conflict,uid


def view(document,clip_id):
    clip=next((c for t in document['timeline']['tracks'] if t['kind'] in ('video','dialogue') for c in t['clips'] if c['id']==clip_id),None)
    if not clip or not clip['asset_id']:raise ValueError('Select a picture or dialogue clip with analyzed speech.')
    asset=read('assets',clip['asset_id'])
    fps=document['timeline']['fps']['numerator']/document['timeline']['fps']['denominator']
    source_end=clip['source_in']+clip['duration']/fps*clip['speed']
    words=[]
    for segment in asset['transcript']:
        for word in segment.get('words',[]):
            start=max(clip['source_in'],float(word['start']));end=min(source_end,float(word['end']))
            if not math.isfinite(start+end) or end<=start:continue
            words.append({'text':word['text'].strip(),'source_start':start,'source_end':end,
                          'start':clip['start']+(start-clip['source_in'])/clip['speed']*fps,
                          'end':clip['start']+(end-clip['source_in'])/clip['speed']*fps})
    if not words:raise ValueError('No measured words in this clip. Analyze its original media first.')
    fingerprint=hashlib.sha256(json.dumps([document['revision'],clip,asset['sha256'],words],sort_keys=True).encode()).hexdigest()
    return {'clip_id':clip_id,'words':words,'fingerprint':fingerprint,'revision':document['revision']}


def propose(document,request):
    current=view(document,request['clip_id'])
    if request['revision']!=document['revision'] or request['fingerprint']!=current['fingerprint']:
        raise Conflict('The clip or transcript changed. Refresh the words before proposing a cut.')
    first,last=request['first_word'],request['last_word']
    if not 0<=first<=last<len(current['words']):raise ValueError('Choose a valid contiguous word selection.')
    words=current['words'][first:last+1]
    # Quantize inward: do not cut surrounding speech outside the selected word bounds.
    start=math.ceil(words[0]['start']-1e-7);end=math.floor(words[-1]['end']+1e-7)
    if end<=start:raise ValueError('This word selection is shorter than one frame. Select a longer phrase.')
    edits=[]
    normalize=lambda text:re.sub(r'[^\w]+','',text.casefold())
    for track in document['timeline']['tracks']:
        if track['kind']!='caption':continue
        for caption in track['clips']:
            if caption['start']>=end or caption['start']+caption['duration']<=start:continue
            covered=[(i,w) for i,w in enumerate(current['words']) if w['start']>=caption['start']-1 and w['end']<=caption['start']+caption['duration']+1]
            if normalize(caption['text'])!=normalize(' '.join(w['text'] for _,w in covered)):
                raise ValueError('A customized caption overlaps this phrase. Adjust that caption first, or regenerate measured captions before using word cuts.')
            edits.append({'type':'delete_clip','id':caption['id'],'ripple':False})
            for side,selected in [('left',[w for i,w in covered if i<first]),('right',[w for i,w in covered if i>last])]:
                if not selected:continue
                left=caption['start'] if side=='left' else end
                right=start if side=='left' else caption['start']+caption['duration']
                if right<=left:continue
                edits.append({'type':'add_clip','track':track['id'],'clip':{**caption,'id':uid(),'text':' '.join(w['text'] for w in selected),
                    'start':left,'duration':right-left,'fade_in':0,'fade_out':0,'keyframes':[]}})
    edits.append({'type':'remove_range','start':start,'end':end})
    apply_operations(document,edits)
    text=' '.join(w['text'] for w in words)
    proposal=EditProposal(project=document['id'],base_revision=document['revision'],provider='local',
        explanation=f'Remove the measured phrase “{text}” and close the gap across all tracks. Review the cut for natural speech.',operations=edits,
        shared_content={'mode':'local','method':'measured_word_selection','payload':{'instruction':'Cut selected words: '+text,'clip_id':request['clip_id']}})
    return put('proposals',proposal.model_dump())
