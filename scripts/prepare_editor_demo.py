"""Prepare a clearly labelled excerpt of actual desktop recording, not simulated UI."""
import json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import ffmpeg
source=ROOT/'exports/ORVYN editor walkthrough.mp4';output=ROOT/'exports/ORVYN Editor Demo.mp4'
filter="setpts=(PTS-STARTPTS)/1.5,drawbox=x=0:y=0:w=iw:h=36:color=black@0.85:t=fill,drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='LOCAL AI EDITING  |  Film generation active in background  |  1.5x recording':fontcolor=white:fontsize=20:x=18:y=8"
subprocess.run([str(ffmpeg()),'-y','-v','error','-ss','80','-t','90','-i',str(source),'-vf',filter,'-an','-r','30','-c:v','libx264','-threads','2','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],check=True)
subprocess.run([str(ffmpeg()),'-v','error','-i',str(output),'-f','null','-'],check=True)
(ROOT/'reports/editor-demo-edit.json').write_text(json.dumps({'source':str(source),'output':str(output),'source_start_seconds':80,'source_duration_seconds':90,'speed':1.5,'added_content':'Explanatory header only; all UI footage is actual Windows Graphics Capture','background_job':'5c1a903b716747d187aa33519ca72687'},indent=2))
