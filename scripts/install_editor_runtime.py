"""Pin official local assistant assets, resume downloads, verify before extraction."""
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from ranged_download import download
from download_models import install


def main():
    repo = 'Qwen/Qwen3-VL-2B-Instruct-GGUF'
    metadata = requests.get(f'https://huggingface.co/api/models/{repo}', timeout=30)
    metadata.raise_for_status()
    revision = metadata.json()['sha']
    response = requests.get(f'https://huggingface.co/api/models/{repo}/tree/{revision}', timeout=30)
    response.raise_for_status()
    names = {'Qwen3VL-2B-Instruct-Q4_K_M.gguf', 'mmproj-Qwen3VL-2B-Instruct-F16.gguf'}
    files = [dict(name=f['path'], size=f['size'], sha256=f['lfs']['oid'], git_blob=None,
                  url=f"https://huggingface.co/{repo}/resolve/{revision}/{f['path']}")
             for f in response.json() if f['path'] in names]
    if len(files) != 2:
        raise RuntimeError('Official model files missing')
    path = ROOT / 'models/manifest.json'
    manifest = json.loads(path.read_text())
    model = dict(id='editor-ai', repo=repo, revision=revision, license='Apache-2.0',
                 task='Local editing assistant and visual analysis', files=files,
                 size=sum(f['size'] for f in files))
    manifest['models'] = [m for m in manifest['models'] if m['id'] != model['id']] + [model]
    path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    os.environ['ORVYN_RANGE_DOWNLOAD'] = '1'
    install('editor-ai')
    release = requests.get('https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/b12393', timeout=30)
    release.raise_for_status()
    release = release.json()
    asset = next(a for a in release['assets'] if a['name'].endswith('-bin-win-cpu-x64.zip'))
    digest = asset.get('digest', '').removeprefix('sha256:')
    if len(digest) != 64:
        raise RuntimeError('Official runtime archive has no SHA256 digest')
    folder = ROOT / 'runtime/llama'; folder.mkdir(parents=True, exist_ok=True)
    archive = download(asset['browser_download_url'], folder / asset['name'], asset['size'], digest)
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            if not (folder / entry.filename).resolve().is_relative_to(folder.resolve()):
                raise ValueError('Archive path escapes runtime directory')
        z.extractall(folder)
    receipt = dict(repo='ggml-org/llama.cpp', revision=release['tag_name'], license='MIT',
                   url=asset['browser_download_url'], size=asset['size'], sha256=digest)
    (ROOT / 'models/editor-runtime.json').write_text(json.dumps(receipt, indent=2))
    print('Local assistant assets verified; real inference still needs testing.', flush=True)


if __name__ == '__main__':
    main()
