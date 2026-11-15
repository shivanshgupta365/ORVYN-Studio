"""Record only the observed ORVYN window; stop FFmpeg gracefully on wall-clock time."""
import argparse,json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import ffmpeg
p=argparse.ArgumentParser();p.add_argument('--hwnd',type=int,required=True);p.add_argument('--seconds',type=int,default=90);p.add_argument('--name',default='ORVYN editor walkthrough');a=p.parse_args()
output=ROOT/'exports'/(a.name+'.mp4');capture=output.with_suffix('.capture.mkv');log=ROOT/'reports'/(a.name+'.log');started=time.time();forced_stop=False
with log.open('w') as stream:
    process=subprocess.Popen([str(ffmpeg()),'-y','-hide_banner','-loglevel','warning','-filter_complex',f'gfxcapture=hwnd={a.hwnd}:max_framerate=15:width=-2:height=-2,hwdownload,format=bgra,fps=15,format=yuv420p','-c:v','libx264','-threads','2','-crf','20','-preset','veryfast','-cluster_time_limit','1000',str(capture)],stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT,creationflags=0x08000000)
    print('Recording ORVYN window only.',flush=True)
    while time.time()-started<a.seconds and process.poll() is None:time.sleep(.5)
    try:process.communicate(b'q\n',timeout=15)
    except subprocess.TimeoutExpired:
        # WGC can wait indefinitely for a fresh frame in a static window. Matroska
        # commits independent clusters, so preserve and validate captured frames.
        forced_stop=True;process.terminate();process.wait()
    if process.returncode and not forced_stop:raise RuntimeError('Capture failed; see '+str(log))
    subprocess.run([str(ffmpeg()),'-y','-v','warning','-i',str(capture),'-map','0:v:0','-c','copy','-movflags','+faststart',str(output)],check=True,stdout=stream,stderr=subprocess.STDOUT,creationflags=0x08000000)
    subprocess.run([str(ffmpeg()),'-v','error','-xerror','-i',str(output),'-f','null','-'],check=True,stdout=stream,stderr=subprocess.STDOUT,creationflags=0x08000000)
probe=subprocess.run([str(Path(ffmpeg()).with_name('ffprobe.exe')),'-v','error','-show_entries','format=duration','-of','json',str(output)],capture_output=True,text=True,check=True,creationflags=0x08000000)
duration=float(json.loads(probe.stdout)['format']['duration'])
if duration<1:raise RuntimeError('Capture contains less than one second; do not publish it.')
(ROOT/'reports'/(a.name+'.json')).write_text(json.dumps({'started':started,'wall_seconds':time.time()-started,'captured_seconds':duration,'forced_capture_stop':forced_stop,'full_decode_passed':True,'visual_review_required':True,'output':str(output),'capture':'Windows Graphics Capture','scope':'observed ORVYN window only'},indent=2))
print(str(output),flush=True)
