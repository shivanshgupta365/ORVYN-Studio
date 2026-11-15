"""Prepare a self-contained personal transfer kit without relocating existing venvs.

Immutable dependencies/models are hard-linked on the build volume to avoid doubling
disk usage. A normal copy to another laptop materializes those files independently.
Bootstrap creates fresh venv interpreters against the included Python distribution.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def link_or_copy(source,target):
    if Path(target).exists():
        if os.path.samefile(source,target):return
        Path(target).unlink()
    if Path(source).suffix.lower() in ('.json','.yaml','.yml','.toml','.ini','.cfg'):
        shutil.copy2(source,target);return
    try:os.link(source,target)
    except OSError:shutil.copy2(source,target)


def copy(source,target,immutable=False,ignore=None):
    if source.is_dir():
        shutil.copytree(source,target,dirs_exist_ok=True,copy_function=link_or_copy if immutable else shutil.copy2,
                        ignore=ignore or shutil.ignore_patterns('__pycache__','.git','*.pyc'))
    else:
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists() and immutable and os.path.samefile(source,target):return
        (link_or_copy if immutable else shutil.copy2)(source,target)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--destination',default=str(ROOT/'exports/ORVYN-Transfer'))
    parser.add_argument('--refresh-app',action='store_true',help='Replace app files in a compatible populated kit')
    args=parser.parse_args()
    dest=Path(args.destination).resolve();engine=dest/'engine'
    if not dest.is_relative_to(ROOT/'exports'):
        raise ValueError('Build destination must remain inside this workspace exports folder')
    python=engine/'python'
    tauri=ROOT/'apps/desktop/src-tauri'
    version=json.loads((tauri/'tauri.conf.json').read_text(encoding='utf-8'))['version']
    installer=tauri/'target/release/bundle/nsis'/f'ORVYN Studio_{version}_x64-setup.exe'
    if not installer.is_file():
        raise FileNotFoundError(f'Build the current Windows installer first: {installer}')
    if args.refresh_app:
        from build_offline_update import check_base
        check_base(dest)
        if not (python/'python.exe').is_file():
            raise FileNotFoundError('The existing kit has no bundled Python.')
    else:
        engine.mkdir(parents=True,exist_ok=True)
        print('Packaging standard Python runtime',flush=True)
        base=Path(sys.base_prefix)
        def runtime_ignore(directory,names):
            ignored=shutil.ignore_patterns('site-packages','__pycache__','*.pyc')(directory,names)
            if Path(directory)==base:ignored.update(set(names)&{'Scripts','Doc','tcl'})
            return ignored
        copy(base,python,immutable=True,ignore=runtime_ignore)
        for name in ('.venv','.venv-comfy','.venv-audio','.venv-qwen'):
            print('Packaging dependencies: '+name,flush=True)
            copy(ROOT/name/'Lib/site-packages',engine/name/'Lib/site-packages',immutable=True)
            subprocess.run([str(python/'python.exe'),'-m','venv','--without-pip','--copies',str(engine/name)],check=True)
            subprocess.run([str(engine/name/'Scripts/python.exe'),'-c','import sys; print(sys.prefix)'],check=True)
        for name in ('ComfyUI','ffmpeg','realesrgan','llama','MuseTalk'):
            if (ROOT/'runtime'/name).exists():
                print('Packaging runtime: '+name,flush=True)
                copy(ROOT/'runtime'/name,engine/'runtime'/name,immutable=True)
        print('Packaging verified model cache',flush=True)
        copy(ROOT/'models',engine/'models',immutable=True,ignore=shutil.ignore_patterns('.cache','*.partial','*.lock'))
    for name in ('backend','scripts','workflows','docs'):
        copy(ROOT/name,engine/name)
    for path in ROOT.glob('requirements*.lock'):copy(path,engine/path.name)
    if (ROOT/'LICENSE').is_file():copy(ROOT/'LICENSE',engine/'docs/ORVYN-LICENSE.txt')
    (engine/'reports').mkdir(exist_ok=True)
    for path in (ROOT/'reports').glob('*benchmark.json'):copy(path,engine/'reports'/path.name)
    for name in ('hardware.json','hardware-final-live.json','musetalk-acceptance.json','local-assistant-extended.json','shot-planner-quality.json'):
        if (ROOT/'reports'/name).exists():copy(ROOT/'reports'/name,engine/'reports'/name)
    copy(installer,dest/'Install ORVYN.exe')
    copy(ROOT/'scripts/bootstrap_transfer.ps1',dest/'Setup ORVYN.ps1')
    (dest/'README.txt').write_text(
        f"ORVYN {version} offline Windows kit\n\n"
        "Extract the entire ZIP. Keep Install ORVYN.exe beside the complete engine folder and run it from the extracted folder. "
        "The kit includes WebView2 setup, Python environments, local tools and model files.\n"
        "No Node.js, Rust, Git, system Python or internet connection is required for installation.\n"
        "Film Studio > New film starts an animation. AI Video Editor starts or opens an edit.\n"
        "For future releases, set a repository under Settings > GitHub update source and use Check GitHub for updates. "
        "Install update from file accepts the same signed ZIP offline.\n\n"
        "Model sources and recovery\n"
        "engine/models/downloadable-models.json lists source URLs, versions, sizes, licenses and SHA-256 hashes.\n"
        "engine/models/licenses contains the upstream license documents. "
        "engine/scripts contains the model installation and repair tools.\n"
        "The included model weights are subject to the upstream terms in engine/docs/THIRD_PARTY_MODELS.md.\n"
        "The model cache has about 59 GB of weights. A full transfer also needs space for the runtime and working media.\n"
        "CUDA generation needs a compatible NVIDIA GPU and driver. The OMEN was tested. "
        "Check compatibility separately on another laptop.\n"
        "Use a portable project ZIP to transfer your work. Optional accounts require a fresh sign-in.\n",
        encoding='utf-8',
    )
    receipt={'path':str(dest),'version':version,'engine':str(engine),'python':str(python/'python.exe'),'contains_credentials':False,
             'model_bytes':sum(p.stat().st_size for p in (engine/'models/cache').rglob('*') if p.is_file()),
             'status':'packaged; fresh-location verification required'}
    (ROOT/'reports/transfer-kit.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt),flush=True)


if __name__=='__main__':main()
