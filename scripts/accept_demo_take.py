"""Preserve provenance when reusing a real, visually reviewed diagnostic take."""
import hashlib
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core import DATA, ROOT, write_json

source = DATA/'projects/review-b518e0fab10f4a69b41a59867818eb9a/scene_3/753e2f564b4f11d4'
destination = DATA/'projects/7c7d0329ba724444a62a47d494e7174b/scene_3/753e2f564b4f11d4'
metrics = json.loads((source/'video-wan22-metrics.json').read_text())
metrics['visual_review'] = {
    'status': 'accepted',
    'purpose': 'Demo final shot: recognizable illustrated dragon with visible orange fire.',
    'sampled_frames': [0, 24, 48, 72],
    'limitation': 'Flame continues to the cut; the complete sneeze-and-disappear action was not achieved.',
}
write_json(source/'video-wan22-metrics.json', metrics)
if destination.exists():
    raise RuntimeError('Destination already exists; do not overwrite another take')
shutil.copytree(source, destination)
checks = []
for path in source.rglob('*'):
    if path.is_file():
        relative = path.relative_to(source)
        original = hashlib.sha256(path.read_bytes()).hexdigest()
        copied = hashlib.sha256((destination/relative).read_bytes()).hexdigest()
        if original != copied:
            raise RuntimeError(f'Copy verification failed: {relative}')
        checks.append({'file': str(relative), 'sha256': original})
write_json(ROOT/'reports/demo-take-provenance.json', {
    'source': str(source), 'destination': str(destination),
    'method': 'Real local Wan inference, reviewed in isolation; byte-identical assets reused by the desktop render.',
    'files': checks, 'visual_review': metrics['visual_review'],
})
print(f'Verified {len(checks)} real asset files. Project settings must still be saved through the editor.')
