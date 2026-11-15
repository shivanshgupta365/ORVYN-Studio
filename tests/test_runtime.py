import sys,threading,time
import pytest
from backend.pipeline import InferenceLock,Pipeline
from backend.core import get
import backend.pipeline as pipeline_module
import backend.core as core

def test_independent_schedulers_share_one_inference_slot():
    a,b=InferenceLock(),InferenceLock()
    assert a.acquire(False)
    try:assert not b.acquire(False)
    finally:a.release()
    assert b.acquire(False)
    b.release()

def test_cancellation_terminates_owned_worker(tmp_path):
    pipeline=Pipeline()
    timer=threading.Timer(.5,pipeline.cancel.set);timer.start()
    try:
        with pytest.raises(InterruptedError):pipeline.command([sys.executable,'-c','import time;time.sleep(60)'],tmp_path/'worker.log')
        assert pipeline.child.poll() is not None
    finally:timer.cancel()

@pytest.mark.parametrize('reference,message',[(None,'SDXL is not installed'),('references/missing.png','Reference image is missing')])
def test_missing_assets_fail_without_fake_outputs(reference,message,monkeypatch):
    monkeypatch.setattr(pipeline_module,'require_resources',lambda *args:None)
    project={'id':'missing-assets','style':'Fantasy anime','aspect':'9:16','mode':'cinema','scenes':[{'id':'one','prompt':'A dragon','seed':1,'reference':reference}]}
    job=Pipeline().launch(project,'image')
    for _ in range(100):
        result=get('jobs',job['id'])
        if result['state']=='failed':break
        time.sleep(.02)
    assert result['state']=='failed'
    assert message in result['message']
    assert not list((core.DATA/'projects/missing-assets').rglob('keyframe.png'))

def test_missing_ffmpeg_is_actionable(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core.shutil,'which',lambda _:None)
    with pytest.raises(RuntimeError,match='ffmpeg missing'):core.ffmpeg()

def test_frame_checkpoint_does_not_keep_interrupted_sequence_tail(tmp_path):
    destination=tmp_path/'frames-wan22';destination.mkdir()
    (destination/'00009.png').write_bytes(b'previous incomplete sequence')
    source=tmp_path/'source.png';source.write_bytes(b'new frame bytes')
    pipeline_module.store_frames([source],destination)
    assert [p.name for p in destination.iterdir()]==['00000.png']
    assert (destination/'00000.png').read_bytes()==source.read_bytes()
    assert next(tmp_path.glob('frames-wan22.interrupted-*')).joinpath('00009.png').exists()

def test_incomplete_or_rejected_video_is_not_a_completed_checkpoint(tmp_path):
    import json
    metrics=tmp_path/'metrics.json';frames=tmp_path/'frames';frames.mkdir()
    (frames/'00000.png').write_bytes(b'frame')
    metrics.write_text(json.dumps({'source_frames':2}))
    assert pipeline_module.video_checkpoint(metrics,frames) is None
    metrics.write_text(json.dumps({'source_frames':1,'visual_review':{'status':'rejected'}}))
    assert pipeline_module.video_checkpoint(metrics,frames) is None
    metrics.write_text(json.dumps({'source_frames':1}))
    assert pipeline_module.video_checkpoint(metrics,frames)['source_frames']==1

def test_injected_cuda_oom_stops_after_three_attempts_without_fake_motion(monkeypatch):
    from PIL import Image
    from backend import scheduler
    monkeypatch.setattr(scheduler.psutil,'virtual_memory',lambda:type('Memory',(),{'available':20*1024**3})())
    monkeypatch.setattr(scheduler,'resources',lambda:{'gpu':{'total_mb':8192,'used_mb':0}})
    monkeypatch.setattr(pipeline_module,'require_resources',lambda *args:None)
    reference=core.DATA/'references/oom-fixture.png';reference.parent.mkdir(exist_ok=True)
    Image.new('RGB',(16,16)).save(reference)
    receipt=core.MODELS/'wan22/verified.json';receipt.parent.mkdir(parents=True,exist_ok=True);receipt.write_text('{}')
    attempts=[];pipeline=Pipeline()
    def injected_oom(*args,**kwargs):
        attempts.append(kwargs['recovery']);raise RuntimeError('CUDA out of memory (injected test)')
    monkeypatch.setattr(pipeline_module.Comfy,'video',injected_oom)
    project={'id':'oom-test','style':'Fantasy anime','aspect':'9:16','mode':'cinema','scenes':[{'id':'one','prompt':'A dragon','seed':1,'reference':'references/oom-fixture.png'}]}
    job=pipeline.launch(project,'render')
    for _ in range(100):
        result=get('jobs',job['id'])
        if result['state']=='failed':break
        time.sleep(.02)
    assert result['state']=='failed' and 'CUDA out of memory' in result['message']
    assert attempts==[False,True,True]
    assert not list((core.DATA/'projects/oom-test').rglob('*.mp4'))
