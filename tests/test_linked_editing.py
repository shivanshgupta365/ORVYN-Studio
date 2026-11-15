import pytest
from backend.studio_document import Asset,Clip,ProjectDocument,put,commit,apply_operations

def paired():
    a=put('assets',Asset(name='Original',original_name='original.mp4',path='original.mp4',sha256='c'*64,size=1,kind='video',duration=20,has_audio=True).model_dump())
    d=ProjectDocument(title='Linked editing');d.asset_ids=[a['id']]
    d.timeline.tracks[0].clips=[Clip(asset_id=a['id'],duration=240,volume=0)]
    d.timeline.tracks[1].clips=[Clip(asset_id=a['id'],duration=240)]
    return commit(d.model_dump())

def pairs(d):return d['timeline']['tracks'][0]['clips'],d['timeline']['tracks'][1]['clips']

def test_move_trim_speed_and_colour_keep_original_sound_in_sync():
    d=paired();v,a=pairs(d);assert v[0]['sync_group']==a[0]['sync_group']
    r=apply_operations(d,[{'type':'update_clip','id':v[0]['id'],'changes':{'start':24,'source_in':1,'duration':96,'speed':2,'saturation':0}}])
    v,a=pairs(r)
    assert all(v[0][k]==a[0][k] for k in ('start','source_in','duration','speed'))
    assert a[0]['saturation']==1 and a[0]['volume']==1

def test_split_then_delete_moves_linked_pair_once_and_preserves_other_tracks():
    d=paired();v,_=pairs(d)
    r=apply_operations(d,[{'type':'split_clip','id':v[0]['id'],'frame':96}]);v,a=pairs(r)
    assert len(v)==len(a)==2 and v[1]['sync_group']==a[1]['sync_group']!=v[0]['sync_group']
    r=apply_operations(r,[{'type':'delete_clip','id':v[0]['id'],'ripple':True}]);v,a=pairs(r)
    assert len(v)==len(a)==1 and v[0]['start']==a[0]['start']==0 and v[0]['source_in']==4

def test_phrase_cut_creates_independent_paired_segments():
    d=paired();r=apply_operations(d,[{'type':'remove_range','start':48,'end':96}]);v,a=pairs(r)
    assert v[0]['sync_group']==a[0]['sync_group']!=v[1]['sync_group']==a[1]['sync_group']
    r=apply_operations(r,[{'type':'update_clip','id':v[1]['id'],'changes':{'start':120}}]);v,a=pairs(r)
    assert v[0]['start']==a[0]['start']==0 and v[1]['start']==a[1]['start']==120

def test_explicit_unlink_survives_validation_and_history():
    d=paired();v,_=pairs(d)
    r=apply_operations(d,[{'type':'update_clip','id':v[0]['id'],'changes':{'sync_group':''}},
                         {'type':'update_clip','id':v[0]['id'],'changes':{'start':24}}])
    r=commit(r,d['revision']);v,a=pairs(r)
    assert v[0]['sync_group']==a[0]['sync_group']=='' and a[0]['start']==0


def test_picture_sound_controls_change_audible_original_without_double_audio():
    d=paired();v,_=pairs(d)
    r=apply_operations(d,[{'type':'update_clip','id':v[0]['id'],'changes':{'volume':.25,'denoise':True}}]);v,a=pairs(r)
    assert v[0]['volume']==0 and not v[0]['denoise']
    assert a[0]['volume']==.25 and a[0]['denoise']
    r=apply_operations(r,[{'type':'update_clip','id':v[0]['id'],'changes':{'volume':0}}]);v,a=pairs(r)
    assert v[0]['volume']==a[0]['volume']==0


@pytest.mark.parametrize('action', ['split','delete','set_volume','set_speed'])
def test_whole_edit_ai_targets_linked_originals_once(action):
    from backend.studio_ai import IntentPlan,intent_operations
    d=paired()
    plan=IntentPlan.model_validate({'summary':'Edit the footage','actions':[{'type':action,'clip_id':'','value':0 if action=='split' else .5,'start':5,'end':0,'text':''}]})
    ops=intent_operations(d,plan)
    assert len(ops)==1
    r=apply_operations(d,ops);v,a=pairs(r)
    if action=='split':assert len(v)==len(a)==2
    if action=='delete':assert v==a==[]
    if action=='set_volume':assert v[0]['volume']==0 and a[0]['volume']==.5
    if action=='set_speed':assert v[0]['speed']==a[0]['speed']==.5 and v[0]['duration']==a[0]['duration']==480
