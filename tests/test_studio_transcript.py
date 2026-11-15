import pytest
from backend.studio_document import Asset,Clip,ProjectDocument,put,commit,read,apply_operations,Conflict
from backend.studio_transcript import view,propose


def fixture():
    asset=put('assets',Asset(name='Speech',original_name='voice.mp4',path='voice.mp4',sha256='c'*64,size=1,kind='video',duration=20,has_audio=True,
        transcript=[{'start':2,'end':8,'text':'A small dragon arrived.', 'words':[
            {'start':2,'end':3,'text':'A'},{'start':3,'end':4,'text':'small'},
            {'start':4,'end':6,'text':'dragon'},{'start':6,'end':8,'text':'arrived.'}]}]).model_dump())
    doc=ProjectDocument(title='Word edits');doc.asset_ids=[asset['id']]
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],start=48,duration=192,source_in=2,speed=2)]
    doc.timeline.tracks[1].clips=[Clip(asset_id=asset['id'],start=48,duration=192,source_in=2,speed=2)]
    doc.timeline.tracks[4].clips=[Clip(start=48,duration=72,text='A small dragon arrived.')]
    saved=commit(doc.model_dump());clip=saved['timeline']['tracks'][0]['clips'][0]
    return saved,clip


def test_word_cut_speed_mapping_audio_and_caption_rebuild():
    doc,clip=fixture();words=view(doc,clip['id'])
    assert words['words'][1]['start']==60 and words['words'][2]['end']==96
    proposal=propose(doc,dict(revision=0,clip_id=clip['id'],fingerprint=words['fingerprint'],first_word=1,last_word=2))
    assert proposal['operations'][-1]=={'type':'remove_range','start':60,'end':96}
    candidate=apply_operations(doc,proposal['operations'])
    assert [c['text'] for c in candidate['timeline']['tracks'][4]['clips']]==['A','arrived.']
    assert [c['start'] for c in candidate['timeline']['tracks'][4]['clips']]==[48,60]
    assert [(c['start'],c['duration'],c['source_in']) for c in candidate['timeline']['tracks'][0]['clips']]==[(48,12,2),(60,144,6)]
    assert read('documents',doc['id'])==doc


def test_stale_selection_custom_caption_and_scene_minimum_rejected():
    doc,clip=fixture();words=view(doc,clip['id']);request=dict(revision=0,clip_id=clip['id'],fingerprint=words['fingerprint'],first_word=1,last_word=2)
    with pytest.raises(Conflict):propose(doc,{**request,'fingerprint':'0'*64})
    custom={**doc,'timeline':{**doc['timeline'],'tracks':[{**t,'clips':[{**c,'text':'Edited caption'} if t['kind']=='caption' else c for c in t['clips']]} for t in doc['timeline']['tracks']]}}
    with pytest.raises(ValueError,match='customized caption'):propose(custom,request)
    scene={**doc,'editing_mode':'scene','scene_min_seconds':4}
    with pytest.raises(ValueError,match='at least'):propose(scene,request)
