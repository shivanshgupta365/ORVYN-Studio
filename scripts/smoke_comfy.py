import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.comfy import Comfy
from backend.core import ROOT
c=Comfy()
try:
    c.start()
    required=['CheckpointLoaderSimple','KSampler','VAEDecodeTiled','Wan22ImageToVideoLatent','UNETLoader','CLIPLoader','SaveImage']
    result={'service':'ComfyUI','connected':True,'nodes':{name:name in c.info for name in required}}
    (ROOT/'reports/comfy-connectivity.json').write_text(json.dumps(result,indent=2))
    (ROOT/'reports/comfy-node-contracts.json').write_text(json.dumps({name:c.info.get(name) for name in required},indent=2))
    print(json.dumps(result))
finally:c.stop()
