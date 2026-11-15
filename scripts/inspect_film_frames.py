"""Sample genuine generated frames for review, without granting film approval."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument('--project', required=True)
parser.add_argument('--shot', type=int, required=True, help='One-based shot number')
args = parser.parse_args()
os.environ.setdefault('ORVYN_DATA', str(Path.home()/'AppData/Local/ORVYN Studio/engine/data'))
from backend.core import DATA, safe_path, read_json

latest = read_json(safe_path(f'projects/{args.project}/latest-export.json'))
shot = latest['quality']['scenes'][args.shot-1]
source = safe_path(shot['source'])
frames = sorted(source.glob('frames-*/*.png'))
if len(frames) < 2:
    raise ValueError('No generated motion frames for this shot')
indices = sorted({round(i*(len(frames)-1)/19) for i in range(20)})
sheet = Image.new('RGB', (900, 4*345), '#11191d')
draw = ImageDraw.Draw(sheet)
for slot, index in enumerate(indices):
    with Image.open(frames[index]) as frame:
        frame.thumbnail((178, 320))
        x, y = slot % 5 * 180, slot // 5 * 345
        sheet.paste(frame, (x+(180-frame.width)//2, y))
        draw.text((x+5, y+323), f'{index/24:.2f}s | frame {index}', fill='#d5e4de')
render_id = safe_path(latest['path']).parent.name
output = ROOT/'reports'/f'{args.project}-{render_id}-shot-{args.shot}-frames.jpg'
sheet.save(output, quality=91)
receipt = {
    'project': args.project, 'shot': args.shot, 'scene': shot['scene'],
    'export': latest['path'], 'source': str(source), 'frames': len(frames),
    'sampled_indices': indices, 'contact_sheet': str(output),
    'first_sha256': hashlib.sha256(frames[0].read_bytes()).hexdigest(),
    'last_sha256': hashlib.sha256(frames[-1].read_bytes()).hexdigest(),
    'review_status': 'Samples only; complete playback and reviewer judgment required',
}
output.with_suffix('.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
print(output)
