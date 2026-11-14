"""Sequential, resumable Hub downloads, pinned revision, full hash verification."""
import argparse
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get('ORVYN_MODELS', ROOT/'models/cache'))

def digest(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    if algorithm == 'sha1': h.update(f'blob {path.stat().st_size}\0'.encode())
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def install(model_id, verify_only=False):
    manifest = json.loads((ROOT/'models/manifest.json').read_text())
    m = next(m for m in manifest['models'] if m['id']==model_id)
    dest = CACHE/model_id
    dest.mkdir(parents=True,exist_ok=True)
    needed = sum(f['size'] for f in m['files'] if not (dest/f['name']).exists())
    if not verify_only and shutil.disk_usage(dest).free < needed + 20*1024**3:
        raise RuntimeError('Insufficient disk space: preserve 20 GiB free after installation')
    verified=[]
    for f in m['files']:
        print(f"{model_id}: {f['name']}",flush=True)
        path = dest/f['name']
        if not verify_only:
            if os.environ.get('ORVYN_RANGE_DOWNLOAD')=='1' and f['size']>16*1024*1024:
                from ranged_download import download
                path=download(f['url'],path,f['size'],f['sha256'])
            else:
                path=Path(hf_hub_download(f.get('repo',m['repo']),f['name'],revision=f.get('revision',m['revision']),local_dir=dest))
        if not path.is_file() or path.stat().st_size!=f['size']: raise RuntimeError(f'Missing/truncated: {path}')
        sha = digest(path)
        if f['sha256'] and sha!=f['sha256']: raise RuntimeError(f'SHA256 mismatch: {path}; keep file for diagnosis')
        if not f['sha256'] and f['git_blob'] and digest(path,'sha1')!=f['git_blob']: raise RuntimeError(f'Git blob mismatch: {path}')
        verified.append(dict(name=f['name'],sha256=sha,size=path.stat().st_size))
    receipt=dict(id=model_id,revision=m['revision'],verified_at=time.time(),files=verified,inference='not_tested')
    (dest/'verified.json').write_text(json.dumps(receipt,indent=2))
    print(f'{model_id}: integrity verified; inference NOT yet verified',flush=True)
    return receipt

if __name__=='__main__':
    from filelock import FileLock
    p=argparse.ArgumentParser(); p.add_argument('models',nargs='+'); p.add_argument('--verify-only',action='store_true'); p.add_argument('--wait-lock',type=int,default=1); a=p.parse_args()
    CACHE.mkdir(parents=True,exist_ok=True)
    with FileLock(str(CACHE/'.installation.lock'),timeout=a.wait_lock):
        for model in a.models: install(model,a.verify_only)
