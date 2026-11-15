"""Run actual reference-conditioned image inference after verified downloads finish."""
import json
import sys
import threading
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.core import DATA,MODELS,write_json
from backend.pipeline import Pipeline,benchmark

deadline=time.time()+1200
while not all((MODELS/name/'verified.json').exists() for name in ('ip-adapter','sdxl-config')):
    if time.time()>deadline:raise TimeoutError('Reference model installation is still incomplete')
    time.sleep(5)
folder=DATA/'benchmarks/ip-adapter/production-test';folder.mkdir(parents=True,exist_ok=True)
reference=DATA/'projects/7c7d0329ba724444a62a47d494e7174b/scene_2'
reference=max(reference.glob('*/keyframe.png'),key=lambda p:p.stat().st_mtime)
scene={'id':'reference-test','prompt':'A tiny friendly turquoise baby dragon with amber eyes and small gold horns sitting beside a glowing paper lantern on a wooden table, cozy apartment, hand drawn fantasy anime, warm amber light and cool teal shadows, cinematic medium closeup.','seed':4621,'reference':str(reference.relative_to(DATA)),'reference_mode':'identity','reference_strength':.65}
pipeline=Pipeline()
metrics=pipeline.identity_image(scene,{'style':'Fantasy anime','aspect':'9:16'},folder/'output.png')
benchmark('ip-adapter',metrics)
print(json.dumps(metrics),flush=True)
