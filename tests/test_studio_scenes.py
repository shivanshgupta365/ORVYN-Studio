import copy,threading
import pytest
from backend.studio_document import Asset,Clip,ProjectDocument,commit,put,apply_operations,read,restore
from backend.studio_scenes import boundaries,prepare,scoped_operations
from backend.studio_ai import sharing_preview


def project(duration=13.5):
    asset=put('assets',Asset(name='Footage',original_name='footage.mp4',path='test-footage.mp4',sha256='b'*64,size=100,kind='video',duration=duration,has_audio=True,
        scenes=[{'start':x,'end':duration} for x in (0,1,3,5,9,12) if x<duration]).model_dump())
    doc=ProjectDocument(title='Scene editing');doc.asset_ids=[asset['id']]
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=round(duration*24),volume=0)]
    doc.timeline.tracks[1].clips=[Clip(asset_id=asset['id'],duration=round(duration*24))]
    return commit(doc.model_dump()),asset


@pytest.mark.parametrize('method,expected',[('sections',[96,96,132]),('detected',[120,96,108])])
def test_scene_divisions_preserve_every_frame_and_aligned_sound(method,expected):
    doc,asset=project();result=prepare(doc,'scene',4,method,threading.Event(),lambda *a:None)
    picture=result['timeline']['tracks'][0]['clips'];sound=result['timeline']['tracks'][1]['clips']
    picture.sort(key=lambda c:c['start']);sound.sort(key=lambda c:c['start'])
    assert [c['duration'] for c in picture]==expected and sum(expected)==324
    assert [(c['start'],c['duration'],c['source_in']) for c in picture]==[(c['start'],c['duration'],c['source_in']) for c in sound]
    assert all(c['duration']>=96 for c in picture)
    undo=restore(doc['id'],0,result['revision']);assert len(undo['timeline']['tracks'][0]['clips'])==1


def test_short_original_stays_whole_and_scene_mode_rejects_shortened_long_source():
    short,_=project(3);result=prepare(short,'scene',4,'sections',threading.Event(),lambda *a:None)
    assert result['timeline']['tracks'][0]['clips'][0]['duration']==72
    doc,_=project();result=prepare(doc,'scene',4,'sections',threading.Event(),lambda *a:None)
    clip=result['timeline']['tracks'][0]['clips'][0]
    with pytest.raises(ValueError,match='at least 4'):apply_operations(result,[{'type':'update_clip','id':clip['id'],'changes':{'duration':72}}])
    whole=prepare(result,'whole',4,'sections',threading.Event(),lambda *a:None)
    assert whole['editing_mode']=='whole' and len(whole['timeline']['tracks'][0]['clips'])==3


def test_scene_ai_cannot_edit_other_shots_and_scopes_shared_transcript():
    doc,asset=project();doc=prepare(doc,'scene',4,'sections',threading.Event(),lambda *a:None)
    clips=sorted(doc['timeline']['tracks'][0]['clips'],key=lambda c:c['start']);selected=clips[1]
    request={'prompt':'Brighten this scene','selected_clip':selected['id']}
    preview=sharing_preview(doc,request)
    assert [c['id'] for c in preview['payload']['clips']]==[selected['id']]
    with pytest.raises(ValueError,match='another scene'):scoped_operations(doc,request,[{'type':'update_clip','id':clips[0]['id'],'changes':{'brightness':.1}}])
    with pytest.raises(ValueError,match='Whole video'):scoped_operations(doc,request,[{'type':'canvas','width':720,'height':1280}])
    operations=scoped_operations(doc,request,[{'type':'delete_clip','id':selected['id'],'ripple':True}])
    result=apply_operations(doc,operations)
    assert len(result['timeline']['tracks'][0]['clips'])==len(result['timeline']['tracks'][1]['clips'])==2


def test_fractional_frame_rate_never_creates_less_than_four_seconds():
    clip={'source_in':0,'speed':1,'duration':405};points=boundaries(clip,{},30000/1001,4,'sections')
    assert points==[120,240]
    assert min([points[0],points[1]-points[0],405-points[-1]])/(30000/1001)>=4
