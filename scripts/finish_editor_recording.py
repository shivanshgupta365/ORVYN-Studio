"""Trim waiting from a real desktop capture; never synthesize application frames."""
import json, subprocess, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.core import ffmpeg
source=ROOT/'exports/ORVYN final editor session.mp4'
output=ROOT/'exports/ORVYN local editor walkthrough.mp4'
ranges=[(32,50,'Independent footage - Wan renders in the background'),
        (69,77,'Preview the local AI portrait proposal'),
        (91,109,'Review the rendered proposal before applying it'),
        (123,134,'Apply the proposal as one undoable edit')]
filters=[]
for i,(start,end,label) in enumerate(ranges):
    filters.append(f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,"
      "drawbox=x=0:y=ih-62:w=iw:h=62:color=0x0c1519@0.95:t=fill,"
      f"drawtext=fontfile='C\\:/Windows/Fonts/segoeui.ttf':text='{label}':x=26:y=h-47:fontsize=26:fontcolor=0xe9e7df,"
      "drawtext=fontfile='C\\:/Windows/Fonts/segoeui.ttf':text='Real desktop capture - waiting time trimmed':x=w-tw-26:y=h-40:fontsize=18:fontcolor=0x9dc5c0"
      f"[v{i}]")
filters.append(''.join(f'[v{i}]' for i in range(len(ranges)))+f'concat=n={len(ranges)}:v=1:a=0[out]')
subprocess.run([str(ffmpeg()),'-y','-v','warning','-i',str(source),'-filter_complex',';'.join(filters),'-map','[out]',
                '-an','-c:v','libx264','-threads','2','-preset','fast','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],check=True)
subprocess.run([str(ffmpeg()),'-v','error','-xerror','-i',str(output),'-f','null','-'],check=True)
probe=json.loads(subprocess.check_output([str(Path(ffmpeg()).with_name('ffprobe.exe')),'-v','error','-show_entries','format=duration:stream=width,height,r_frame_rate','-of','json',str(output)]))
(ROOT/'reports/editor-walkthrough-delivery.json').write_text(json.dumps({'source':str(source),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
 'output':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'ranges_seconds':ranges,'playback_speed':1,
 'full_decode_passed':True,'probe':probe,'scope':'Real installed desktop recording. Local proposal preview and Apply while a separate Wan film job runs. Waiting removed, labels added. No generated interface frames.'},indent=2))
print(str(output))
