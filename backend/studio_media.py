"""Managed originals, bounded proxies and offline media analysis."""
import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
import os
from pathlib import Path
from array import array
from filelock import FileLock,Timeout
from .core import DATA, ROOT, MODELS, ffmpeg, safe_path, write_json,read_json
from .studio_document import Asset, read, put, uid
from .scheduler import lease

MEDIA_EXTENSIONS = {'.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v', '.wav', '.mp3', '.flac', '.m4a', '.ogg', '.png', '.jpg', '.jpeg', '.webp'}


def run(args, log, cancel=None, timeout=3600, cwd=None):
    cancel = cancel or threading.Event()
    log = Path(log); log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf-8') as out:
        child = subprocess.Popen([str(a) for a in args], stdout=out, stderr=subprocess.STDOUT,
                                 cwd=cwd, creationflags=0x08000000)
        started = time.monotonic()
        try:
            while child.poll() is None:
                if cancel.wait(.15):
                    raise InterruptedError('Operation cancelled')
                if time.monotonic() - started > timeout:
                    raise TimeoutError('Media operation timed out')
            if child.returncode:
                raise ValueError('Media processing failed: ' + log.read_text(errors='replace')[-1800:])
        finally:
            if child.poll() is None:
                child.terminate()
                try: child.wait(timeout=10)
                except subprocess.TimeoutExpired: child.kill(); child.wait()


def probe(path):
    result = subprocess.run([ffmpeg('ffprobe'), '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                            capture_output=True, timeout=30, creationflags=0x08000000)
    if result.returncode:
        raise ValueError('The file is not readable media')
    return json.loads(result.stdout)


def digest(path, cancel=None):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b''):
            if cancel and cancel.is_set():
                raise InterruptedError('Import cancelled')
            h.update(chunk)
    return h.hexdigest()


def cache_status():
    settings=DATA/'proxy-cache.json'
    limit=read_json(settings).get('limit_gb',8) if settings.exists() else 8
    used=sum(p.stat().st_size for p in (DATA/'library').glob('*/proxy.mp4') if p.is_file())
    return {'limit_gb':limit,'used_gb':round(used/1024**3,3),'used_bytes':used}


def import_media(source, cancel, report, provenance=None):
    lock=FileLock(str(DATA/'media-import.lock'))
    while True:
        if cancel.is_set():raise InterruptedError('Import cancelled while waiting')
        try:lock.acquire(timeout=.2);break
        except Timeout:continue
    try:return _import_media(source,cancel,report,provenance)
    finally:lock.release()


def _import_media(source, cancel, report, provenance=None):
    source = Path(source).resolve()
    if not source.is_file() or source.suffix.lower() not in MEDIA_EXTENSIONS:
        raise ValueError('Choose a supported local video, audio or image file')
    report('Inspecting original media', 5)
    info = probe(source)
    video = next((s for s in info['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    audio = next((s for s in info['streams'] if s['codec_type'] == 'audio'), None)
    if not video and not audio:
        raise ValueError('No supported video or audio stream')
    image = source.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}
    duration = float(info.get('format', {}).get('duration', 0))
    if not image and not 0 < duration <= 12 * 3600:
        raise ValueError('Media must have a valid duration under twelve hours')
    if shutil.disk_usage(DATA).free < source.stat().st_size * 1.3 + 5 * 1024 ** 3:
        raise ValueError('Not enough disk space for the original and proxy')
    report('Verifying source and preserving original', 10)
    checksum = digest(source, cancel)
    existing = next((a for a in read('assets') if a['sha256'] == checksum and safe_path(a['path']).is_file()), None)
    if existing:
        return existing
    folder = DATA / 'library' / checksum; folder.mkdir(parents=True, exist_ok=True)
    target = folder / ('original' + source.suffix.lower())
    if not target.exists():
        temporary = target.with_suffix(target.suffix + '.partial')
        with source.open('rb') as inp, temporary.open('wb') as out:
            for block in iter(lambda: inp.read(8 * 1024 * 1024), b''):
                if cancel.is_set(): raise InterruptedError('Import cancelled')
                out.write(block)
        if digest(temporary, cancel) != checksum:
            raise ValueError('Original changed during import; try again')
        temporary.replace(target)
    asset = Asset(name=source.name, original_name=source.name, path=str(target.relative_to(DATA)),
                  sha256=checksum, size=target.stat().st_size, kind='image' if image else 'video' if video else 'audio',
                  duration=duration, width=video.get('width', 0) if video else 0,
                  height=video.get('height', 0) if video else 0, fps=video.get('avg_frame_rate', '0/1') if video else '0/1',
                  has_audio=bool(audio), provenance=provenance or {'kind': 'imported_original'})
    write_json(folder / 'source-probe.json', info)
    if video and not image:
        report('Creating lightweight editing proxy', 35)
        proxy = folder / 'proxy.mp4'
        cache=cache_status();cache_limit=cache['limit_gb']*1024**3;cached_bytes=cache['used_bytes']
        estimated_proxy=duration*160_000
        if cached_bytes+estimated_proxy>cache_limit:
            raise ValueError('The editing cache is full. Increase its size in Settings before importing more footage; originals have been preserved.')
        # FFmpeg autorotates phone footage. Originals and colour metadata remain intact.
        filters = 'scale=640:360:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,fps=24'
        if video.get('color_transfer') in ('smpte2084', 'arib-std-b67'):
            filters = 'zscale=t=linear:npl=100,format=gbrpf32le,tonemap=hable,zscale=p=bt709:t=bt709:m=bt709,' + filters
        run([ffmpeg(), '-y', '-v', 'error', '-i', target, '-map', '0:v:0', '-map', '0:a:0?', '-vf', filters,
             '-c:v', 'libx264', '-threads', '2', '-preset', 'veryfast', '-crf', '25', '-maxrate','1M','-bufsize','2M','-pix_fmt', 'yuv420p',
             '-c:a', 'aac', '-b:a','128k','-ac', '2', '-ar', '48000', '-movflags', '+faststart', proxy], folder / 'proxy.log', cancel)
        asset.proxy = str(proxy.relative_to(DATA))
    if audio:
        report('Building audio waveform', 75)
        # Bound decoded waveform data to about 43 MB even for a twelve-hour source.
        raw = subprocess.run([ffmpeg(), '-v', 'error', '-i', target, '-vn', '-ac', '1', '-ar', '250', '-f', 'f32le', '-'],
                             capture_output=True, timeout=300, creationflags=0x08000000)
        if raw.returncode == 0:
            samples = array('f'); samples.frombytes(raw.stdout)
            step = max(1, len(samples) // 1200)
            asset.waveform = [round(max(abs(v) for v in samples[i:i+step]), 4) for i in range(0, len(samples), step)]
    report('Original and proxy ready', 95)
    return put('assets', asset.model_dump())


def analyze(asset_id, cancel, report):
    asset = Asset.model_validate(read('assets', asset_id))
    source = safe_path(asset.path); folder = source.parent
    if asset.has_audio:
        report('Waiting for resources to transcribe locally', 10)
        with lease('editing', 'Editor transcription', cancel):
            output = folder / 'transcript'
            request = dict(task='whisper', input=str(source), output=str(output), models=str(MODELS), language=None)
            write_json(folder / 'transcribe-request.json', request)
            run([ROOT / '.venv-audio/Scripts/python.exe', ROOT / 'scripts/audio_worker.py', folder / 'transcribe-request.json'], folder / 'transcribe.log', cancel)
            asset.transcript = json.loads(Path(str(output) + '.json').read_text())['segments']
        report('Detecting speech gaps', 55)
        run([ffmpeg(), '-hide_banner', '-i', source, '-vn', '-af', 'silencedetect=noise=-35dB:d=0.6', '-f', 'null', '-'], folder / 'silence.log', cancel)
        content = (folder / 'silence.log').read_text(errors='replace')
        events = re.findall(r'silence_(start|end): ([\d.]+)', content)
        ranges = []; start = None
        for kind, value in events:
            if kind == 'start': start = float(value)
            elif start is not None: ranges.append([start, float(value)]); start = None
        if start is not None: ranges.append([start, asset.duration])
        asset.provenance['silences'] = ranges
    if asset.kind == 'video':
        report('Detecting scene boundaries', 70)
        log = folder / 'scenes.log'
        run([ffmpeg(), '-hide_banner', '-i', safe_path(asset.proxy or asset.path), '-vf', "select='gt(scene,0.30)',showinfo", '-an', '-f', 'null', '-'], log, cancel)
        times = [0.] + [float(t) for t in re.findall(r'pts_time:([\d.]+)', log.read_text(errors='replace'))]
        times = sorted(set(t for t in times if t < asset.duration))
        asset.scenes = [dict(start=t, end=times[i+1] if i+1 < len(times) else asset.duration) for i, t in enumerate(times)]
        asset.stills=[]
        for n in range(6):
            at=min(asset.duration-.05,asset.duration*(n+.5)/6)
            target=folder/f'analysis-{n}.jpg'
            run([ffmpeg(),'-y','-v','error','-ss',str(at),'-i',source,'-frames:v','1','-vf','scale=512:512:force_original_aspect_ratio=decrease','-q:v','3',target],folder/f'still-{n}.log',cancel)
            asset.stills.append({'path':str(target.relative_to(DATA)),'time':at})
    return put('assets', asset.model_dump())


def relink(asset_id, source):
    asset = read('assets', asset_id)
    source = Path(source).resolve()
    if not source.is_file() or digest(source) != asset['sha256']:
        raise ValueError('Relink requires the exact original file; import changed footage separately')
    target = safe_path(asset['path']); target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return asset
