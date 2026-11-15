"""HTTP Range fallback for networks that stall large streaming Hub transfers."""
import argparse
import hashlib
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

def download(url,destination,size,sha256=None):
    path=Path(destination);path.parent.mkdir(parents=True,exist_ok=True)
    part=Path(str(path)+'.partial')
    def verify(candidate):
        if not sha256:return
        h=hashlib.sha256()
        with candidate.open('rb') as f:
            for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
        if h.hexdigest().lower()!=sha256.lower():raise RuntimeError('SHA256 mismatch; file preserved for diagnosis')
    if path.exists() and path.stat().st_size==size:
        verify(path)
        return path
    offset=part.stat().st_size if part.exists() else 0
    if offset>size:raise RuntimeError('Partial file is larger than expected')
    def fetch(bounds):
            start,end=bounds
            for attempt in range(5):
                try:
                    r=requests.get(url,headers={'Range':f'bytes={start}-{end}'},timeout=(20,90))
                    r.raise_for_status()
                    expected=f'bytes {start}-{end}/{size}'
                    if r.status_code!=206 or r.headers.get('Content-Range')!=expected or len(r.content)!=end-start+1:
                        raise RuntimeError(f'Invalid Range response: {r.status_code} {r.headers.get("Content-Range")} expected {expected}')
                    return r.content
                except Exception:
                    if attempt==4:raise
                    time.sleep(min(2**attempt,16))
    with part.open('ab') as out, ThreadPoolExecutor(max_workers=4) as pool:
        while offset<size:
            chunk_size=int(os.environ.get('ORVYN_DOWNLOAD_CHUNK_MB','4'))*1024*1024
            bounds=[(start,min(size-1,start+chunk_size-1)) for start in range(offset,min(size,offset+4*chunk_size),chunk_size)]
            for chunk in pool.map(fetch,bounds):
                out.write(chunk);out.flush();offset+=len(chunk)
            print(f'{path.name}: {offset}/{size} ({offset/size:.1%})',flush=True)
    verify(part)
    os.replace(part,path)
    return path

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('url');p.add_argument('destination');p.add_argument('size',type=int);p.add_argument('--sha256');a=p.parse_args()
    download(a.url,a.destination,a.size,a.sha256)
