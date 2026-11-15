"""Gated experimental MuseTalk integration for a stationary human-face image."""
import json
from .core import ROOT,DATA,MODELS,write_json,safe_path,ffmpeg,read_json
from .studio_document import read
from .studio_media import run,import_media
from .scheduler import lease


def capability():
    installed=all((MODELS/name/'verified.json').exists() for name in ('musetalk','musetalk-vae','musetalk-whisper'))
    report=ROOT/'reports/musetalk-acceptance.json'
    evidence=read_json(report) if report.exists() else {}
    enabled=installed and evidence.get('loading_passed') is True and evidence.get('memory_passed') is True and evidence.get('visual_sync_approved') is True
    return {'installed':installed,'enabled':enabled,'experimental':True,
            'reason':evidence.get('reason','Loading, synchronization and visual quality still require acceptance.'),
            'limitations':'Stationary, tightly cropped human faces only. Stylized faces, nonhuman characters and moving heads are not supported.'}


def generate(portrait_id,audio_id,crop,job,cancel,report):
    status=capability()
    if not status['enabled']:raise ValueError('Experimental lip sync is disabled: '+status['reason'])
    portrait=read('assets',portrait_id);audio=read('assets',audio_id)
    if portrait['kind']!='image' or not audio['has_audio']:raise ValueError('Choose a face image and a source with audio.')
    if not 0<audio['duration']<=30:raise ValueError('Experimental lip sync supports up to 30 seconds of audio.')
    folder=DATA/'lipsync'/job['id'];folder.mkdir(parents=True,exist_ok=True)
    speech=folder/'speech.wav'
    run([ffmpeg(),'-y','-v','error','-i',safe_path(audio['path']),'-vn','-ac','1','-ar','16000',speech],folder/'audio.log',cancel)
    request={'models':str(MODELS),'image':str(safe_path(portrait['path'])),'audio':str(speech),'crop':crop,'output':str(folder/'frames')}
    write_json(folder/'request.json',request);report('Waiting for local lip-sync resources',10)
    with lease('editing','Experimental human lip sync',cancel,min_ram_gb=4):
        report('Generating human-face lip sync',25)
        run([ROOT/'.venv-comfy/Scripts/python.exe',ROOT/'scripts/musetalk_worker.py',folder/'request.json'],folder/'inference.log',cancel)
    report('Encoding synchronized media',85)
    output=folder/'lipsync.mp4'
    run([ffmpeg(),'-y','-v','error','-framerate','24','-i',folder/'frames/%05d.png','-i',speech,'-c:v','libx264','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-shortest',output],folder/'encode.log',cancel)
    return import_media(output,cancel,report,{'kind':'experimental_local_lipsync','model':'MuseTalk 1.5','portrait':portrait_id,'audio':audio_id,'crop':crop,'metrics':read_json(folder/'frames/metrics.json')})
