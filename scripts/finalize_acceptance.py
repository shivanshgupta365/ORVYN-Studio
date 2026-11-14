"""Validate the native-exported demo and record the first-film milestone."""
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core import ROOT, DATA, get, ffmpeg, write_json, resources

project_id='7c7d0329ba724444a62a47d494e7174b'
job_id='eee27da1720c46fab8c8ccb8397b9b85'
project=get('projects',project_id)
job=get('jobs',job_id)
assert job['state']=='completed'
folder=DATA/'projects'/project_id/'exports'/job_id
export=ROOT/'exports/The Dragon in My Apartment.mp4'
captions=export.with_suffix('.srt')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(export)==sha(folder/'film.mp4')
assert sha(captions)==sha(folder/'captions.srt')
probe=json.loads(subprocess.check_output([str(ffmpeg('ffprobe')),'-v','error','-show_streams','-show_format','-of','json',str(export)],creationflags=0x08000000))
decode=subprocess.run([str(ffmpeg()),'-v','error','-i',str(export),'-f','null','-'],capture_output=True,text=True,creationflags=0x08000000)
assert decode.returncode==0 and not decode.stderr.strip()
transcript=json.loads((ROOT/'reports/demo-transcription.json').read_text())
words=lambda text:re.findall(r"[a-z]+",text.lower())
assert words(' '.join(s['text'] for s in transcript['segments']))==words(' '.join(s['narration'] for s in project['scenes']))
quality=json.loads((folder/'quality.json').read_text())
quality['visual_review']={
    'status':'accepted_for_first_film_demo',
    'evidence':'Actual desktop playback reached 13.5417 s; sampled exported frames 1, 3.7, 5.8, 10 and 12.5 s.',
    'limitations':['Minor generative line/scale drift remains.','The last flame persists to the cut; the full sneeze-and-disappear motion was not achieved.','Egg hatching is conveyed by a cut, not a continuous transformation.'],
}
write_json(folder/'quality.json',quality)
write_json(DATA/'projects'/project_id/'latest-export.json',{'path':str((folder/'film.mp4').relative_to(DATA)),'quality':quality})
report={
    'recorded_at':time.time(),'status':'first_film_milestone_passed','full_product_spec_complete':False,
    'project':project_id,'render_job':job_id,'desktop':'Installed per-user Tauri application',
    'gui_actions':['Project creation','Reference image import','Scene editing and saving','Generate film','Preview playback through end','Export MP4 using native Save As','Export SRT using native Save As'],
    'real_media':{'first_two_shots':'LTX-Video distilled 2B','last_shot':'Wan 2.2 TI2V-5B','keyframes':'SDXL and an imported SDXL character frame','narration':'Kokoro','transcription':'Whisper Small','music':'ACE-Step 1.5','enhancement':'Real-ESRGAN anime x2'},
    'take_provenance':'reports/demo-take-provenance.json: final reviewed Wan take reused byte-for-byte; first two shots generated in the desktop project.',
    'export':{'path':str(export),'sha256':sha(export),'bytes':export.stat().st_size,'matches_render':True,'full_decode_passed':True},
    'captions':{'path':str(captions),'sha256':sha(captions),'matches_render':True,'segments':3},
    'audio':{'final_mix_transcription_matches_all_script_words':True,'mean_volume_db':-20.9,'peak_volume_db':-3.7,'evidence':'reports/demo-audio-validation.txt'},
    'quality':quality,'probe':probe,
    'checks':{'automated':'32 passed','native_recovery':'reports/restart-recovery.json','native_cancel':'reports/gui-cancellation.json','model_inventory':'reports/model-inventory.json','installer':'reports/installer.json'},
    'untested':['User ChatGPT login, account eligibility and live planning','Clean-machine standalone installation','Qwen voices other than Ryan','Physical GPU OOM recovery (injected error path tested)'],
    'unfinished':['Advanced series/character memory','IP-Adapter identity conditioning','Advanced timeline editing','Multi-character dialogue and lip-sync','Hindi/Hinglish narration','Standalone engine/runtime installer'],
}
write_json(ROOT/'reports/acceptance.json',report)
write_json(ROOT/'reports/hardware-final-live.json',resources())
write_json(ROOT/'reports/continuation.json',{'task':'ORVYN first-film milestone','status':'passed','demo':str(export),'report':'reports/acceptance.json','full_product_spec_complete':False,'next_priorities':report['unfinished'],'user_action_for_optional_planning':'Own ChatGPT login and consent; not needed for local rendering'})
write_json(ROOT/'reports/qwen-quality-review.json',{'status':'seeded_sampling_passed','benchmark':'41d5fcee61f34d1e9524b01540c3aa72','verification':'data/benchmarks/qwen/41d5fcee61f34d1e9524b01540c3aa72/verification.json','result':'Whisper recognized the exact sentence without the leading filler heard in the earlier transcription.','rejected_trial':{'id':'2cbd87c12c374995bb1541f17456cf2c','reason':'Greedy decoding exceeded the expected short speech runtime; stopped and returned to official sampling behavior with a reproducible seed.'}})
print(json.dumps({'status':report['status'],'export':report['export'],'duration':quality['duration']},indent=2))
