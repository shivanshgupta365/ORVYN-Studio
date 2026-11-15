"""One deterministic timeline compiler for proposal previews and final exports."""
import json
import math
import shutil
from pathlib import Path
from .core import DATA, ffmpeg, safe_path, write_json
from .studio_document import ProjectDocument, read, validate_assets
from .studio_media import run, probe
from .audio_filters import normalize


def atempo(speed):
    stages = []
    while speed < .5:
        stages.append('atempo=0.5'); speed /= .5
    while speed > 2:
        stages.append('atempo=2'); speed /= 2
    return ','.join(stages + [f'atempo={speed:.8f}'])


def stamp(seconds, separator=','):
    ms = round(seconds * 1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}{separator}{ms%1000:03}'


def subtitles(doc, folder):
    fps = float(doc.timeline.fps.value)
    clips = sorted((c for t in doc.timeline.tracks if t.kind == 'caption' and not t.muted for c in t.clips), key=lambda c: c.start)
    srt = '\n\n'.join(f'{i+1}\n{stamp(c.start/fps)} --> {stamp((c.start+c.duration)/fps)}\n{c.text}' for i, c in enumerate(clips))
    vtt = 'WEBVTT\n\n' + '\n\n'.join(f'{stamp(c.start/fps, ".")} --> {stamp((c.start+c.duration)/fps, ".")}\n{c.text}' for c in clips)
    (folder / 'captions.srt').write_text(srt, encoding='utf-8')
    (folder / 'captions.vtt').write_text(vtt, encoding='utf-8')


def key_expression(clip, property):
    keys = sorted(clip.keyframes, key=lambda k: k.frame)
    if not keys:
        return str(getattr(clip, property))
    expression = str(getattr(keys[-1], property))
    for left, right in reversed(list(zip(keys, keys[1:]))):
        a, b = getattr(left, property), getattr(right, property)
        lerp = f'({a}+({b}-{a})*(on-{left.frame})/{right.frame-left.frame})'
        expression = f'if(lt(on,{right.frame}),{lerp},{expression})'
    return f'if(lt(on,{keys[0].frame}),{getattr(keys[0],property)},{expression})'


def render(document, folder, cancel, report, preview=False, format='mp4', stems=False):
    from .scheduler import cpu_lease
    report('Waiting for an available CPU export slot',5)
    with cpu_lease('Timeline preview' if preview else 'Timeline export',cancel):
        return _render(document,folder,cancel,report,preview,format,stems)


def _render(document, folder, cancel, report, preview=False, format='mp4', stems=False):
    doc = ProjectDocument.model_validate(document); validate_assets(doc)
    timeline = doc.timeline; fps = float(timeline.fps.value)
    if not timeline.frames:
        raise ValueError('Add a clip before rendering')
    if timeline.frames / fps > 12 * 3600:
        raise ValueError('Timeline exceeds twelve hours')
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    estimated_bytes = int(timeline.frames / fps * (35_000_000 if format=='prores' else 2_000_000))
    if shutil.disk_usage(folder).free < estimated_bytes + 512 * 1024**2:
        raise ValueError('Not enough disk space for this export. Free space or shorten the timeline.')
    write_json(folder / 'render-snapshot.json', doc.model_dump())
    width, height = timeline.width, timeline.height
    if preview:
        ratio = min(640 / width, 360 / height, 1)
        width, height = max(2, round(width * ratio / 2) * 2), max(2, round(height * ratio / 2) * 2)
    duration = timeline.frames / fps
    rate = f'{timeline.fps.numerator}/{timeline.fps.denominator}'
    args = [ffmpeg(), '-y', '-hide_banner', '-loglevel', 'warning', '-filter_complex_threads', '1']
    filters = [f'color=c=black:s={width}x{height}:r={rate}:d={duration}[background]',
               f'anullsrc=r=48000:cl=stereo,atrim=duration={duration}[silence]']
    audio = {'dialogue': [], 'music': []}
    video_label = 'background'; index = 0
    captions = []
    for track in timeline.tracks:
        if track.muted: continue
        for clip in sorted(track.clips, key=lambda c: (c.start, c.id)):
            start, length = clip.start / fps, clip.duration / fps
            end = start + length
            if track.kind in ('graphics', 'caption') and not clip.asset_id:
                captions.append((track.kind, clip, start, end))
                continue
            asset = read('assets', clip.asset_id)
            source = safe_path(asset.get('proxy') if preview and asset.get('proxy') else asset['path'])
            if not source.is_file(): raise ValueError(f'Missing original: {asset["name"]}. Relink it in the library.')
            if asset['kind'] == 'image': args += ['-loop', '1', '-framerate', rate]
            args += ['-i', source]
            if track.kind in ('video', 'graphics') and asset['kind'] in ('video', 'image'):
                label = f'v{index}'
                fit = (f'scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}'
                       if clip.fit == 'cover' else f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2')
                chain = f'[{index}:v]trim=start={clip.source_in}:duration={length*clip.speed},setpts=(PTS-STARTPTS)/{clip.speed},fps={rate},{fit},setsar=1'
                if clip.keyframes or clip.scale != 1 or clip.x or clip.y:
                    z, x, y = (key_expression(clip, p) for p in ('scale', 'x', 'y'))
                    chain += f",zoompan=z='{z}':x='(iw-iw/zoom)*(({x})+1)/2':y='(ih-ih/zoom)*(({y})+1)/2':d=1:s={width}x{height}:fps={rate}"
                chain += f',eq=brightness={clip.brightness}:contrast={clip.contrast}:saturation={clip.saturation},format=yuva420p'
                if clip.fade_in: chain += f',fade=t=in:st=0:d={clip.fade_in/fps}:alpha=1'
                if clip.fade_out: chain += f',fade=t=out:st={length-clip.fade_out/fps}:d={clip.fade_out/fps}:alpha=1'
                chain += f',setpts=PTS+{start}/TB[{label}]'
                filters.append(chain)
                next_label = f'composite{index}'
                filters.append(f"[{video_label}][{label}]overlay=eof_action=pass:repeatlast=0:enable='gte(t,{start})*lt(t,{end})'[{next_label}]")
                video_label = next_label
            if asset['has_audio'] and clip.volume > 0 and track.kind != 'graphics':
                label = f'a{index}'
                chain = f'[{index}:a]atrim=start={clip.source_in}:duration={length*clip.speed},asetpts=N/SR/TB,{atempo(clip.speed)},aresample=48000,aformat=channel_layouts=stereo,volume={clip.volume}'
                if clip.denoise: chain += ',highpass=f=70,afftdn=nf=-25'
                if clip.fade_in: chain += f',afade=t=in:st=0:d={clip.fade_in/fps}'
                if clip.fade_out: chain += f',afade=t=out:st={length-clip.fade_out/fps}:d={clip.fade_out/fps}'
                # adelay can emit padding with NOPTS after a trimmed AAC input.
                # Rebuild timestamps from samples so silence occupies its timeline
                # interval instead of being discarded by the mixer/encoder.
                chain += f',adelay={round(start*48000)}S:all=1,asetpts=N/SR/TB,apad,atrim=duration={duration}[{label}]'
                filters.append(chain)
                audio['music' if track.kind == 'music' else 'dialogue'].append(label)
            index += 1
    for n, (kind, clip, start, end) in enumerate(captions):
        if clip.shape!='text':
            from PIL import Image,ImageDraw
            shape=Image.new('RGBA',(width,height),(0,0,0,0));draw=ImageDraw.Draw(shape)
            sw,sh=width*clip.shape_width,height*clip.shape_height
            left=(width-sw)*(clip.x+1)/2;top=(height-sh)*(clip.y+1)/2
            color=tuple(int(clip.color[i:i+2],16) for i in (1,3,5))+(round(clip.opacity*255),)
            bounds=(left,top,left+sw,top+sh)
            (draw.ellipse if clip.shape=='ellipse' else draw.rectangle)(bounds,fill=color)
            shape_path=folder/f'shape-{n}.png';shape.save(shape_path)
            args+=['-loop','1','-framerate',rate,'-i',shape_path]
            effect=f'[{index}:v]trim=duration={end-start},format=rgba'
            if clip.fade_in:effect+=f',fade=t=in:st=0:d={clip.fade_in/fps}:alpha=1'
            if clip.fade_out:effect+=f',fade=t=out:st={end-start-clip.fade_out/fps}:d={clip.fade_out/fps}:alpha=1'
            effect+=f',setpts=PTS-STARTPTS+{start}/TB[shape{n}]';filters.append(effect)
            x=f'-w*max(0,1-(t-{start})/0.5)' if clip.animation=='slide' else '0'
            y=f'h*max(0,1-(t-{start})/0.5)' if clip.animation=='rise' else '0'
            label=f'shapecomposite{n}'
            filters.append(f"[{video_label}][shape{n}]overlay=x='{x}':y='{y}':eof_action=pass:repeatlast=0:enable='gte(t,{start})*lt(t,{end})'[{label}]")
            index+=1;video_label=label;continue
        textfile = folder / f'text-{n}.txt'; textfile.write_text(clip.text, encoding='utf-8')
        label = f'text{n}'
        size = max(12, round(clip.font_size * width / timeline.width))
        font={'sans':'arial.ttf','serif':'georgia.ttf','mono':'consola.ttf'}[clip.font_family]
        y = f'h-text_h-{max(18,round(height*.07))}' if kind == 'caption' else f'(h-text_h)*{(clip.y+1)/2}'
        x=f'(w-text_w)*{(clip.x+1)/2}'
        if clip.animation=='rise':y+=f'+h*max(0,1-(t-{start})/0.5)'
        if clip.animation=='slide':x+=f'-w*max(0,1-(t-{start})/0.5)'
        alpha=str(clip.opacity)
        if clip.fade_in:alpha+=f'*min(1,max(0,(t-{start})/{clip.fade_in/fps}))'
        if clip.fade_out:alpha+=f'*min(1,max(0,({end}-t)/{clip.fade_out/fps}))'
        # Text is read from a file with expansion disabled, never interpolated as a filter.
        filters.append(f"[{video_label}]drawtext=textfile=text-{n}.txt:expansion=none:fontfile='C\\:/Windows/Fonts/{font}':fontsize={size}:fontcolor={clip.color}:x='{x}':y='{y}':alpha='{alpha}':box=1:boxcolor=black@0.45:boxborderw=8:enable='gte(t,{start})*lt(t,{end})'[{label}]")
        video_label = label
    filters.append('[silence]asplit=2[silenced][silencem]')
    for kind, silent in (('dialogue', 'silenced'), ('music', 'silencem')):
        labels = [silent] + audio[kind]
        filters.append(''.join(f'[{l}]' for l in labels) + f'amix=inputs={len(labels)}:duration=first:normalize=0[{kind}mix]')
    if stems and not preview:
        for kind in ('dialogue', 'music'):
            filters.append(f'[{kind}mix]asplit=2[{kind}main][{kind}stem]')
    else:
        for kind in ('dialogue', 'music'): filters.append(f'[{kind}mix]anull[{kind}main]')
    if timeline.duck_music and audio['dialogue'] and audio['music']:
        filters += ['[dialoguemain]asplit=2[voice][control]',
                    '[musicmain][control]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=400[bed]',
                    '[voice][bed]amix=inputs=2:duration=first:normalize=0[mixed]']
    else:
        filters.append('[dialoguemain][musicmain]amix=inputs=2:duration=first:normalize=0[mixed]')
    # A silent multi-input mix can produce non-finite samples in loudnorm.
    # Never normalize a known-empty mix; also keep source silence finite before
    # the limiter/encoder rather than allowing NaNs to become full-scale noise.
    audio_filter = normalize()+',' if timeline.normalize_audio and any(audio.values()) else ''
    # Dynamic normalization changes the sample rate and can leave negative PTS
    # on longer mixes. Rebase after all lookahead/resampling, then pad/trim by
    # sample count so the muxer cannot discard the start or shorten the tail.
    samples=round(duration*48000)
    filters.append(f'[mixed]{audio_filter}alimiter=limit=0.89:level=0:latency=1,aresample=48000,asetpts=N/SR/TB,apad=whole_len={samples},atrim=end_sample={samples}[sound]')
    filters.append(f'[{video_label}]trim=duration={duration},setpts=PTS-STARTPTS,format=yuv420p[picture]')
    (folder / 'filters.txt').write_text(';\n'.join(filters), encoding='utf-8')
    output = folder / ('preview.mp4' if preview else 'master.mov' if format == 'prores' else 'edit.mp4')
    args += ['-/filter_complex', folder / 'filters.txt', '-map', '[picture]', '-map', '[sound]', '-t', str(duration), '-r', rate]
    if format == 'prores' and not preview:
        args += ['-c:v', 'prores_ks', '-profile:v', '3', '-pix_fmt', 'yuv422p10le', '-c:a', 'pcm_s24le']
    else:
        args += ['-c:v', 'libx264', '-preset', 'veryfast' if preview else 'fast', '-crf', '25' if preview else '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart']
    args += ['-threads', '2', '-ar', '48000', '-ac', '2', output]
    if stems and not preview:
        for kind in ('dialogue', 'music'):
            args += ['-map', f'[{kind}stem]', '-c:a', 'pcm_s24le', '-ar', '48000', folder / f'{kind}.wav']
    report('Rendering preview' if preview else 'Rendering timeline snapshot', 30)
    run(args, folder / 'ffmpeg.log', cancel, cwd=folder)
    report('Checking frame timing and decoding', 90)
    info = probe(output)
    video = next(s for s in info['streams'] if s['codec_type'] == 'video')
    sound = next(s for s in info['streams'] if s['codec_type'] == 'audio')
    if (video['width'], video['height']) != (width, height): raise ValueError('Export dimensions did not match the timeline')
    if abs(float(info['format']['duration']) - duration) > max(.10, 2/fps): raise ValueError('Export duration did not match the timeline')
    if abs(float(sound.get('start_time',0)))>1/48000 or abs(float(sound['duration'])-duration)>1/48000:
        raise ValueError('Export audio timing did not match the timeline')
    run([ffmpeg(), '-v', 'error', '-i', output, '-f', 'null', '-'], folder / 'decode.log', cancel)
    subtitles(doc, folder)
    result = dict(output=str(output.relative_to(DATA)), revision=doc.revision, frames=timeline.frames,
                  duration=duration, width=width, height=height, fps=rate, decode_passed=True,
                  audio_samples=samples, audio_start_seconds=0,
                  source_resolution='Original sources are scaled to the timeline canvas',
                  captions=str((folder/'captions.srt').relative_to(DATA)), vtt=str((folder/'captions.vtt').relative_to(DATA)))
    if format == 'prores' and not preview:
        # WebView2 cannot display ProRes. Keep the master as the downloadable
        # output and derive a browser-compatible viewing copy from its bytes.
        report('Preparing master playback copy', 94)
        playback = folder / 'master-playback.mp4'
        run([ffmpeg(), '-y', '-v', 'error', '-i', output, '-map', '0:v:0', '-map', '0:a:0',
             '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
             '-threads', '2', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', playback],
            folder / 'playback-encode.log', cancel)
        playback_info = probe(playback)
        playback_video = next(s for s in playback_info['streams'] if s['codec_type'] == 'video')
        if int(playback_video.get('nb_frames', 0)) != timeline.frames:
            raise ValueError('Master playback copy did not preserve timeline frame count')
        run([ffmpeg(), '-v', 'error', '-xerror', '-i', playback, '-f', 'null', '-'],
            folder / 'playback-decode.log', cancel)
        result['playback_output'] = str(playback.relative_to(DATA))
        result['playback_note'] = 'H.264 viewing copy; Save file keeps the ProRes master'
    if stems and not preview:
        result['stems'] = [str((folder/f'{kind}.wav').relative_to(DATA)) for kind in ('dialogue', 'music')]
    write_json(folder / 'quality.json', result)
    return result
