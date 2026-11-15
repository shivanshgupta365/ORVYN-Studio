"""Generated media fixtures exercise the editor; these are not AI inference evidence."""
import json
import subprocess
import threading
from collections import namedtuple
import pytest
from backend.core import DATA,ffmpeg,safe_path
from backend.studio_media import import_media,run,probe,relink
from backend.studio_document import ProjectDocument,Clip,commit,read
from backend.studio_render import render


def test_muting_linked_picture_silences_the_exported_original_sound(tmp_path):
    from array import array
    from backend.studio_document import apply_operations
    cancel=threading.Event();report=lambda *a:None;source=tmp_path/'audible-original.mp4'
    run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','color=c=teal:s=160x128:r=24:d=1',
         '-f','lavfi','-i','sine=frequency=440:duration=1','-c:v','libx264','-threads','2','-c:a','aac',source],tmp_path/'tone.log')
    asset=import_media(source,cancel,report);doc=ProjectDocument();doc.asset_ids=[asset['id']]
    doc.timeline.width=160;doc.timeline.height=128
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=24,volume=0)]
    doc.timeline.tracks[1].clips=[Clip(asset_id=asset['id'],duration=24)]
    original=commit(doc.model_dump());picture=original['timeline']['tracks'][0]['clips'][0]
    muted=apply_operations(original,[{'type':'update_clip','id':picture['id'],'changes':{'volume':0}}])
    peaks=[]
    for name,document in [('audible',original),('muted',muted)]:
        result=render(document,DATA/'studio'/doc.id/name,cancel,report)
        raw=subprocess.check_output([ffmpeg(),'-v','error','-i',DATA/result['output'],'-vn','-ac','1','-f','f32le','-'],creationflags=0x08000000)
        samples=array('f');samples.frombytes(raw);peaks.append(max(map(abs,samples)))
    assert peaks[0]>.01 and peaks[1]<.0001


def test_normalizing_silent_source_audio_never_creates_noise(tmp_path):
    from array import array
    cancel=threading.Event();report=lambda *a:None;source=tmp_path/'silent-original.mp4'
    run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','color=c=teal:s=160x128:r=24:d=1',
         '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','1','-c:v','libx264','-threads','2','-c:a','aac',source],tmp_path/'silence.log')
    asset=import_media(source,cancel,report);doc=ProjectDocument();doc.asset_ids=[asset['id']]
    doc.timeline.width=160;doc.timeline.height=128
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=24)]
    result=render(doc.model_dump(),DATA/'studio'/doc.id/'silent',cancel,report)
    raw=subprocess.check_output([ffmpeg(),'-v','error','-i',DATA/result['output'],'-vn','-ac','1','-f','f32le','-'],creationflags=0x08000000)
    samples=array('f');samples.frombytes(raw)
    assert max(map(abs,samples))<.0001


@pytest.mark.parametrize('preview', [False, True])
def test_trimmed_audio_keeps_silence_before_and_after_its_timeline_position(tmp_path,preview):
    from array import array
    cancel=threading.Event();report=lambda *a:None;source=tmp_path/'delayed-original.mp4'
    run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','color=c=teal:s=160x128:r=24:d=5',
         '-f','lavfi','-i','sine=frequency=440:duration=5','-c:v','libx264','-threads','2','-c:a','aac',source],tmp_path/'delay.log')
    asset=import_media(source,cancel,report);doc=ProjectDocument();doc.asset_ids=[asset['id']]
    doc.timeline.width=160;doc.timeline.height=128
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=120,volume=0)]
    # A trimmed and accelerated source must sound only during [2, 3) seconds.
    doc.timeline.tracks[1].clips=[Clip(asset_id=asset['id'],source_in=1.25,start=48,duration=24,speed=2)]
    result=render(doc.model_dump(),DATA/'studio'/doc.id/'delay',cancel,report,preview=preview)
    raw=subprocess.check_output([ffmpeg(),'-v','error','-i',DATA/result['output'],'-vn','-ar','48000','-ac','1','-f','f32le','-'],creationflags=0x08000000)
    samples=array('f');samples.frombytes(raw)
    peak=lambda start,end:max(map(abs,samples[round(start*48000):round(end*48000)]))
    assert peak(0,1.95)<.0001
    assert .01<peak(2.1,2.9)<1
    assert peak(3.1,4.9)<.0001


@pytest.mark.parametrize('music', [False,True])
@pytest.mark.parametrize('voice', [False,True])
def test_film_finishing_preserves_requested_silence_or_music(tmp_path,music,voice):
    from array import array
    from PIL import Image
    from backend.pipeline import Pipeline
    from backend.studio_document import uid
    # Explicit storyboard fixture, never evidence of AI motion generation.
    id=uid();folder=DATA/'projects'/id;folder.mkdir(parents=True)
    image=folder/'keyframe.png';Image.new('RGB',(160,128),'teal').save(image)
    project={'id':id,'aspect':'16:9','mode':'storyboard','motion_timing':'native','scenes':[]}
    if music:
        path=folder/'music.wav'
        run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','sine=frequency=220:duration=1',path],folder/'music.log')
        project['music_path']=str(path)
    speech=None
    if voice:
        speech=folder/'voice.wav'
        run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','sine=frequency=440:duration=0.7','-ar','24000','-ac','1',speech],folder/'voice.log')
    assets=[{'duration':1,'folder':folder,'frames':None,'image':image,'voice':speech,'scene':{'id':'test'},'transcript':{'segments':[]}}]
    output=Pipeline().assemble(project,assets,folder,{'id':uid()},lambda *a:None)
    raw=subprocess.check_output([ffmpeg(),'-v','error','-i',output,'-vn','-ac','1','-f','f32le','-'],creationflags=0x08000000)
    samples=array('f');samples.frombytes(raw);peak=max(map(abs,samples))
    assert .0001<peak<1 if music or voice else peak<.0001


def test_phone_vfr_rotation_no_audio_long_unicode_and_export_agreement(tmp_path):
    cancel=threading.Event();report=lambda *a:None
    base=tmp_path/'raw.mp4';source=tmp_path/('Footage café हिन्दी '+'long-name-'*12+'.mp4')
    run([ffmpeg(),'-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3',
         '-vf',"select='if(lt(t,1),1,not(mod(n,3)))'",'-fps_mode','vfr','-an','-c:v','libx264','-threads','2',base],tmp_path/'vfr.log')
    run([ffmpeg(),'-y','-v','error','-display_rotation:v:0','90','-i',base,'-c','copy',source],tmp_path/'rotation.log')
    info=probe(source);assert any(abs(x.get('rotation',0))==90 for x in info['streams'][0].get('side_data_list',[]))
    assert info['streams'][0]['avg_frame_rate']!='30/1'
    asset=import_media(source,cancel,report);assert not asset['has_audio']
    proxy=probe(safe_path(asset['proxy']))['streams'][0]
    assert proxy['height']>proxy['width'] and proxy['avg_frame_rate']=='24/1'
    doc=ProjectDocument(title='VFR rotate');doc.asset_ids=[asset['id']]
    doc.timeline.width=320;doc.timeline.height=180
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],source_in=.5,duration=48)]
    doc=commit(doc.model_dump());outputs=[]
    for preview in (True,False):
        output=render(doc,DATA/'studio'/doc['id']/str(preview),cancel,report,preview=preview)
        streams=probe(DATA/output['output'])['streams'];video=next(s for s in streams if s['codec_type']=='video')
        assert int(video['nb_frames'])==48 and any(s['codec_type']=='audio' for s in streams)
        pixels=subprocess.check_output([ffmpeg(),'-v','error','-ss','1','-i',DATA/output['output'],'-frames:v','1','-vf','scale=32:18','-f','rawvideo','-pix_fmt','rgb24','-'],creationflags=0x08000000)
        outputs.append(pixels)
    assert sum(abs(a-b) for a,b in zip(*outputs))/len(outputs[0])<12
    original=safe_path(asset['path']);original.unlink()
    with pytest.raises(ValueError,match='Missing original'):render(doc,DATA/'studio'/doc['id']/'missing',cancel,report)
    relink(asset['id'],source);assert original.exists()
    with pytest.raises(ValueError,match='exact original'):relink(asset['id'],base)


def test_disk_exhaustion_rejects_export_before_encode(tmp_path,monkeypatch):
    from PIL import Image
    import backend.studio_render as renderer
    source=tmp_path/'disk.png';Image.new('RGB',(128,128),'navy').save(source)
    asset=import_media(source,threading.Event(),lambda *a:None)
    doc=ProjectDocument();doc.asset_ids=[asset['id']];doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'])]
    Space=namedtuple('Space','total used free');monkeypatch.setattr(renderer.shutil,'disk_usage',lambda p:Space(100,99,1))
    with pytest.raises(ValueError,match='disk space'):render(doc.model_dump(),DATA/'disk-failure',threading.Event(),lambda *a:None)
    assert not (DATA/'disk-failure/edit.mp4').exists()


@pytest.mark.parametrize('frames',[24,325])
def test_prores_cleanup_stems_and_otio_retiming(tmp_path,frames):
    from backend.studio_api import otio
    source=tmp_path/'sound.mp4';cancel=threading.Event();report=lambda *a:None
    run([ffmpeg(),'-y','-v','error','-f','lavfi','-i',f'color=navy:s=160x128:r=24:d={frames/12}','-f','lavfi','-i',f'sine=frequency=300:duration={frames/12}','-c:v','libx264','-threads','2','-c:a','aac',source],tmp_path/'source.log')
    asset=import_media(source,cancel,report);doc=ProjectDocument();doc.asset_ids=[asset['id']]
    doc.timeline.width=160;doc.timeline.height=128
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=frames,speed=2,denoise=True)]
    doc=commit(doc.model_dump());result=render(doc,DATA/'studio'/doc['id']/'prores',cancel,report,format='prores',stems=True)
    streams=probe(DATA/result['output'])['streams'];assert streams[0]['codec_name']=='prores'
    assert streams[0]['pix_fmt']=='yuv422p10le' and streams[1]['codec_name']=='pcm_s24le'
    assert int(streams[1]['nb_frames'])==frames*2000
    assert float(streams[1]['start_time'])==0
    playback=probe(DATA/result['playback_output'])['streams']
    assert playback[0]['codec_name']=='h264' and playback[1]['codec_name']=='aac'
    assert int(playback[0]['nb_frames'])==int(streams[0]['nb_frames'])==frames
    assert (playback[0]['width'],playback[0]['height'])==(160,128)
    assert result['output'].endswith('master.mov')
    assert all(probe(DATA/p)['streams'][0]['codec_name']=='pcm_s24le' for p in result['stems'])
    interchange=json.loads((DATA/otio(doc['id'])['output']).read_text())
    clip=interchange['tracks']['children'][0]['children'][0]
    assert clip['source_range']['duration']['value']==frames
    assert clip['effects'][0]['time_scalar']==2


def test_interrupted_encoder_releases_resources_and_snapshot_can_retry(tmp_path):
    from PIL import Image
    from backend.scheduler import status
    source=tmp_path/'cancel-source.png';Image.new('RGB',(640,360),'teal').save(source)
    asset=import_media(source,threading.Event(),lambda *a:None)
    doc=ProjectDocument(title='Interrupted export');doc.asset_ids=[asset['id']]
    doc.timeline.width=640;doc.timeline.height=360
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'],duration=24*60)]
    snapshot=commit(doc.model_dump());cancel=threading.Event();timer=None
    def report(message,progress):
        nonlocal timer
        if progress==30:timer=threading.Timer(.15,cancel.set);timer.start()
    folder=DATA/'studio'/doc.id/'interrupted'
    with pytest.raises(InterruptedError):render(snapshot,folder,cancel,report)
    if timer:timer.join()
    assert not (folder/'quality.json').exists() and not status()['cpu']
    snapshot['timeline']['tracks'][0]['clips'][0]['duration']=24
    result=render(snapshot,DATA/'studio'/doc.id/'retry',threading.Event(),lambda *a:None)
    assert result['decode_passed'] and result['frames']==24
