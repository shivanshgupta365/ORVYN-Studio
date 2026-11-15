"""Verify real rendered sources and a desktop-saved film; visual approval is separate."""
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault('ORVYN_DATA',str(Path.home()/'AppData/Local/ORVYN Studio/engine/data'))
from backend.core import DATA,ffmpeg,read_json,safe_path

p=argparse.ArgumentParser();p.add_argument('--project',required=True);p.add_argument('--saved');args=p.parse_args()
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
latest=read_json(safe_path('projects/'+args.project+'/latest-export.json'))
film=safe_path(latest['path']);folder=film.parent;snapshot=read_json(folder/'render-snapshot.json')
quality=read_json(folder/'quality.json');rows=[];previous=None
assert quality['motion_timing']=='native'
for direction,shot in zip(snapshot['scenes'],quality['scenes'],strict=True):
    source=safe_path(shot['source']);engine=direction.get('video_engine','project')
    if engine=='project':engine=snapshot['video_engine']
    metrics=read_json(source/f'video-{engine}-metrics.json')
    frames=sorted((source/f'frames-{engine}').glob('*.png'))
    assert metrics['source_fps']==24 and len(frames)==metrics['source_frames']
    assert len(frames)/24>=shot['duration'] and shot['kind']=='AI motion at native 24 fps'
    continuation=direction.get('continuity')=='continue'
    matches=sha(source/'keyframe.png')==sha(previous) if continuation and previous else None
    if continuation:assert matches,'Continuation must use the actual preceding final frame'
    rows.append({'scene':direction['id'],'duration':shot['duration'],'engine':engine,
                 'source_frames':len(frames),'source_fps':24,'source_size':[metrics['source_width'],metrics['source_height']],
                 'continuity':direction.get('continuity','cut'),'previous_final_frame_matches':matches,
                 'source':str(source),'shot_sha256':shot['sha256'],
                 'script_word_recall':shot.get('script_word_recall')})
    previous=frames[-1]
probe=json.loads(subprocess.check_output([str(Path(ffmpeg()).with_name('ffprobe.exe')),'-v','error','-show_streams','-show_format','-of','json',str(film)]))
video=next(s for s in probe['streams'] if s['codec_type']=='video')
audio=next(s for s in probe['streams'] if s['codec_type']=='audio')
duration=sum(s['duration'] for s in rows)
assert int(video['nb_frames'])==round(duration*24) and video['r_frame_rate']=='24/1'
assert video['codec_name']=='h264' and audio['codec_name']=='aac'
subprocess.run([str(ffmpeg()),'-v','error','-xerror','-i',str(film),'-f','null','-'],check=True)
receipt={'project':args.project,'render':folder.name,'film':str(film),'sha256':sha(film),'native_video_seconds':duration,
         'encoded_video_frames':int(video['nb_frames']),'export_size':[video['width'],video['height']],
         'audio_seconds':audio.get('duration'),'container_seconds':probe['format']['duration'],
         'full_decode_passed':True,'scenes':rows,'visual_review':'Required; these checks do not establish action, continuity or artistic quality.'}
if args.saved:
    saved=Path(args.saved).resolve();assert sha(saved)==sha(film)
    receipt.update(desktop_saved_to=str(saved),saved_byte_identical=True)
out=ROOT/'reports'/f'{args.project}-delivery-integrity.json';out.write_text(json.dumps(receipt,indent=2))
print(out)
