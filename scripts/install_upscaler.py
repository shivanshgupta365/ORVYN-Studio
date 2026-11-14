"""Pinned official NCNN package; hashes recorded after the first source-verified download."""
import hashlib,json,zipfile
from pathlib import Path
from ranged_download import download
ROOT=Path(__file__).resolve().parents[1]
URL='https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip'
SHA='abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d'
SIZE=45474481

def main():
    archive=download(URL,ROOT/'runtime/realesrgan.zip',SIZE,SHA)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=SHA:raise RuntimeError('Upscaler archive hash mismatch')
    target=ROOT/'runtime/realesrgan';target.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise RuntimeError('Archive CRC failure')
        for item in z.infolist():
            dest=(target/item.filename).resolve()
            if not dest.is_relative_to(target.resolve()):raise RuntimeError('Unsafe archive member')
        z.extractall(target)
    files=[dict(name=str(p.relative_to(target)).replace('\\','/'),size=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in target.rglob('*') if p.is_file() and p.suffix in ('.exe','.dll','.bin','.param')]
    receipt={'id':'realesrgan','revision':'v0.2.5.0-windows-20220424','files':files,'source':URL,'archive_sha256':SHA,'hash_provenance':'Calculated from official release download; publisher did not provide a digest','inference':'not_tested'}
    folder=ROOT/'models/cache/realesrgan';folder.mkdir(parents=True,exist_ok=True)
    (folder/'verified.json').write_text(json.dumps(receipt,indent=2))
    manifest={'version':1,'models':[{'id':'realesrgan','repo':'https://github.com/xinntao/Real-ESRGAN','revision':receipt['revision'],'license':'BSD-3-Clause','task':'anime upscaling','storage':'runtime/realesrgan','size':sum(f['size'] for f in files),'files':files,'archive':{'url':URL,'name':'realesrgan-ncnn-vulkan-20220424-windows.zip','size':SIZE,'sha256':SHA,'hash_provenance':receipt['hash_provenance']}}]}
    (ROOT/'models/optional-manifest.json').write_text(json.dumps(manifest,indent=2))
    print('Official upscaler integrity verified; inference remains separate.')
if __name__=='__main__':main()
