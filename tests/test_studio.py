import copy
import json
import threading
from pathlib import Path
import pytest
from backend.core import DATA, ffmpeg
from backend.studio_document import (ProjectDocument, Clip, Asset, Conflict, commit, read, put,
    apply_operations, restore, history, uid)
from backend.studio_media import import_media, run, probe
from backend.studio_render import render


@pytest.fixture
def asset():
    return put('assets',Asset(name='Test footage',original_name='test.mp4',path='test.mp4',sha256='a'*64,
        size=100,kind='video',duration=20,width=320,height=180,has_audio=True).model_dump())


def document(asset):
    doc=ProjectDocument(title='Editing test');doc.asset_ids=[asset['id']]
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],name='Original',duration=240)]
    return commit(doc.model_dump())


def test_revision_conflict_and_atomic_restore(asset):
    doc=document(asset);clip=doc['timeline']['tracks'][0]['clips'][0]
    edited=apply_operations(doc,[{'type':'split_clip','id':clip['id'],'frame':96}])
    saved=commit(edited,doc['revision'],'Split')
    assert len(saved['timeline']['tracks'][0]['clips'])==2
    assert saved['timeline']['tracks'][0]['clips'][1]['source_in']==4
    with pytest.raises(Conflict):commit(edited,doc['revision'])
    restored=restore(doc['id'],0,saved['revision'])
    assert restored['revision']==2 and len(restored['timeline']['tracks'][0]['clips'])==1
    assert len(history(doc['id']))==3
    assert read('documents',doc['id'])==restored


def test_invalid_batch_leaves_project_unchanged(asset):
    doc=document(asset);clip=doc['timeline']['tracks'][0]['clips'][0]
    with pytest.raises(ValueError):
        apply_operations(doc,[{'type':'update_clip','id':clip['id'],'changes':{'volume':.2}},
                              {'type':'update_clip','id':clip['id'],'changes':{'source_in':500}}])
    assert read('documents',doc['id'])==doc


def test_nan_out_of_bounds_and_duplicate_ids(asset):
    doc=document(asset);clip=doc['timeline']['tracks'][0]['clips'][0]
    for changes in ({'speed':float('nan')},{'volume':-1},{'duration':0},{'unknown':'bad'}):
        with pytest.raises(ValueError):apply_operations(doc,[{'type':'update_clip','id':clip['id'],'changes':changes}])
    with pytest.raises(ValueError):apply_operations(doc,[{'type':'add_clip','track':'video','clip':clip}])


def test_renderer_real_frame_timing_and_text(tmp_path):
    """Deterministic colour fixtures verify editing only; they are not AI inference evidence."""
    source=tmp_path/'Unicode footage café.mp4';cancel=threading.Event();report=lambda *a:None
    run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','color=c=teal:s=320x180:r=24:d=3',
         '-f','lavfi','-i','sine=frequency=440:duration=3','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',source],tmp_path/'fixture.log')
    a=import_media(source,cancel,report)
    doc=ProjectDocument(title='Frame accuracy');doc.timeline.width=320;doc.timeline.height=180;doc.asset_ids=[a['id']]
    doc.timeline.tracks[0].clips=[Clip(asset_id=a['id'],duration=48,source_in=.5,fade_in=6,fade_out=6)]
    doc.timeline.tracks[3].clips=[Clip(text="100% local: it's editable",start=12,duration=24,font_size=20),
        Clip(shape='ellipse',shape_width=.2,shape_height=.2,opacity=.6,animation='rise',duration=48,fade_in=6,fade_out=6)]
    doc.timeline.tracks[4].clips=[Clip(text='Caption',duration=48,font_size=18)]
    doc=commit(doc.model_dump())
    result=render(doc,DATA/'studio'/doc['id']/'test-render',cancel,report,stems=True)
    assert result['frames']==48 and result['decode_passed']
    assert abs(result['duration']-2)<.01
    video=next(s for s in probe(DATA/result['output'])['streams'] if s['codec_type']=='video')
    assert int(video['nb_frames'])==48
    assert all((DATA/p).is_file() for p in result['stems'])
    assert "Caption" in (DATA/result['captions']).read_text()


def test_no_cloud_request_without_explicit_consent(monkeypatch):
    from backend import studio_ai
    monkeypatch.setattr(studio_ai.requests,'post',lambda *a,**k:pytest.fail('Unexpected network request'))
    for provider in ('api_key','chatgpt'):
        with pytest.raises(ValueError,match='approve'):
            studio_ai.complete(provider,'anything','instructions','private prompt',{},threading.Event())


def test_ripple_range_keeps_audio_and_captions_aligned(asset):
    doc=document(asset)
    doc['timeline']['tracks'][1]['clips']=[Clip(asset_id=asset['id'],duration=240).model_dump()]
    doc['timeline']['tracks'][4]['clips']=[Clip(start=144,duration=48,text='After the pause').model_dump()]
    result=apply_operations(doc,[dict(type='remove_range',start=48,end=96)])
    video=result['timeline']['tracks'][0]['clips'];audio=result['timeline']['tracks'][1]['clips']
    assert [(c['start'],c['duration'],c['source_in']) for c in video]==[(c['start'],c['duration'],c['source_in']) for c in audio]
    assert video[1]['source_in']==4
    assert result['timeline']['tracks'][4]['clips'][0]['start']==96


def test_provider_consent_is_bound_to_revision_and_selected_content(asset):
    from backend.studio_ai import sharing_preview
    doc=document(asset);request={'prompt':'Make it vertical','selected_frames':[]}
    first=sharing_preview(doc,request)
    changed=copy.deepcopy(doc);changed['revision']+=1
    assert sharing_preview(changed,request)['hash']!=first['hash']
    with pytest.raises(ValueError):sharing_preview(doc,{**request,'selected_frames':['host-id.json']})


def test_render_snapshot_does_not_change_when_live_project_is_edited(asset):
    doc=document(asset);snapshot=copy.deepcopy(doc);clip=doc['timeline']['tracks'][0]['clips'][0]
    commit(apply_operations(doc,[dict(type='update_clip',id=clip['id'],changes={'volume':.2})]),doc['revision'])
    assert snapshot['timeline']['tracks'][0]['clips'][0]['volume']==1


@pytest.mark.parametrize('priority', ['editing', 'rendering'])
def test_priority_waits_until_active_stage_finishes(monkeypatch,priority):
    import time
    from backend import scheduler
    monkeypatch.setattr(scheduler.psutil,'virtual_memory',lambda:type('Memory',(),{'available':20*1024**3})())
    scheduler.set_priority(priority);order=[];release=threading.Event();entered=threading.Event()
    def active():
        with scheduler.lease('rendering','active'):
            entered.set();release.wait(5);order.append('active')
    def waiting(kind):
        with scheduler.lease(kind,kind):order.append(kind)
    first=threading.Thread(target=active);first.start();assert entered.wait(2)
    rendering=threading.Thread(target=waiting,args=('rendering',));editing=threading.Thread(target=waiting,args=('editing',))
    rendering.start();editing.start()
    for _ in range(100):
        if len(scheduler.status()['waiting'])==2:break
        time.sleep(.01)
    assert order==[], 'Changing priority must not interrupt an active model stage'
    release.set()
    for thread in (first,rendering,editing):thread.join(5);assert not thread.is_alive()
    assert order==['active',priority,'rendering' if priority=='editing' else 'editing']
    scheduler.set_priority('editing')
