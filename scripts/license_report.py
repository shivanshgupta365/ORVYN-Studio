import json
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1]
dest=ROOT/'docs/model-sources';dest.mkdir(exist_ok=True)
manifest=json.loads((ROOT/'models/manifest.json').read_text())
lines=['# Model source and license report','','Pinned file URLs, exact byte sizes and SHA256 values are in `models/manifest.json`. Repository metadata is not a promise of hardware compatibility.','','| Model | License from source metadata | Download GB | Revision |','| --- | --- | ---: | --- |']
for m in manifest['models']:
    lines.append(f"| {m['id']} | {m['license']} | {m['size']/1e9:.3f} | {m['revision']} |")
    for name in ['README.md','LICENSE','LICENSE.md','LICENSE.txt']:
        r=requests.get(f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{name}",timeout=30)
        if r.ok:(dest/f"{m['id']}-{name}").write_text(r.text,encoding='utf-8')
lines+=['','SDXL uses CreativeML Open RAIL++-M terms with use restrictions, not an unrestricted permissive license. Wan repackaging is from Comfy-Org and its upstream model is Wan-AI/Wan2.2-TI2V-5B. Kokoro and Qwen metadata declare Apache-2.0. Whisper conversion metadata declares MIT. Retain all applicable notices and review the saved source cards before distribution.','','Optional LTX, ACE-Step, Real-ESRGAN, IP-Adapter and LoRAs are not approved by this manifest. They require their own verified model files, licenses and completed hardware tests.','','No rights to third-party songs, voices or uploaded characters are granted by installing these models. ORVYN’s demonstration chime is synthesized locally and original.']
(ROOT/'docs/MODELS.md').write_text('\n'.join(lines),encoding='utf-8')
