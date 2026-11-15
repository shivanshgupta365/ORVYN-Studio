"""Install the bundled local engine using included Python; no developer tools or network."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path


def copy_dependency(source,target):
    source,target=Path(source),Path(target)
    # venv rewrites these executables when relocating the bundled Python environment.
    # Separate copies let another installation keep running during setup.
    launcher = source.parent.name.lower() == 'scripts' and source.suffix.lower() == '.exe'
    if target.exists():
        before,after=source.stat(),target.stat()
        shared_launcher = launcher and after.st_nlink > 1
        if not shared_launcher:
            if os.path.samefile(source,target):return str(target)
            if before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns:return str(target)
        target.unlink()
    if not launcher and source.suffix.lower() not in ('.json','.yaml','.yml','.toml','.ini','.cfg','.py','.ps1','.md'):
        try:os.link(source,target);return str(target)
        except OSError:pass
    return shutil.copy2(source,target)


def stop_orphaned_backend(source, app):
    """Release this installation's backend files after Restart Manager closes ORVYN."""
    sys.path.insert(0, str(source/'.venv/Lib/site-packages'))
    import psutil

    engine = app/'engine'
    desktop = app/'orvyn-studio.exe'
    interpreters = {engine/'python/python.exe', engine/'.venv/Scripts/python.exe'}
    processes = list(psutil.process_iter(['exe']))
    if any(p.info['exe'] and Path(p.info['exe']) == desktop for p in processes):
        raise RuntimeError('Quit ORVYN Studio before updating the local engine.')

    workers = {}
    for process in processes:
        if not process.info['exe'] or Path(process.info['exe']) not in interpreters:
            continue
        try:
            args = process.cmdline()
            if args[1:3] != ['-m', 'backend.main'] or Path(process.cwd()).resolve() != engine:
                continue
            for child in process.children(recursive=True):
                workers[child.pid] = child
            workers[process.pid] = process
        except psutil.NoSuchProcess:
            continue
    if workers:
        print('Stopping the previous ORVYN backend before replacing the runtime',flush=True)
        for worker in workers.values():
            try:
                worker.terminate()
            except psutil.NoSuchProcess:
                pass
        _, remaining = psutil.wait_procs(list(workers.values()), timeout=15)
        if remaining:
            raise RuntimeError('The previous ORVYN engine is still stopping. Reopen the installer to retry.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--app-dir',required=True);args=parser.parse_args()
    source=Path(__file__).resolve().parents[1];app=Path(args.app_dir).resolve();target=app/'engine'
    if app==Path(app.anchor) or target==source:raise ValueError('Choose a separate application installation directory')
    app.mkdir(parents=True,exist_ok=True)
    if not (source/'python/python.exe').is_file():raise ValueError('Included Python is missing. Copy the complete offline kit.')
    required=10*1024**3
    if source.stat().st_dev!=app.stat().st_dev:required+=sum(p.stat().st_size for p in source.rglob('*') if p.is_file())
    if shutil.disk_usage(app).free<required:raise ValueError('Not enough disk space for the local runtime and a 10 GB working reserve.')
    stop_orphaned_backend(source,app)
    # Preserve existing installed data. Never copy credentials or build/test projects from the kit.
    for name in ('backend','scripts','workflows','docs','python','models','runtime','.venv','.venv-comfy','.venv-audio','.venv-qwen','reports'):
        print('Installing '+name,flush=True)
        shutil.copytree(source/name,target/name,dirs_exist_ok=True,copy_function=copy_dependency,
                        ignore=shutil.ignore_patterns('__pycache__','.git','.cache','*.partial','*.lock','*.pyc'))
    python=target/'python/python.exe'
    for name in ('.venv','.venv-comfy','.venv-audio','.venv-qwen'):
        result = subprocess.run([python,'-m','venv','--without-pip','--copies',target/name],
                                creationflags=0x08000000,stderr=subprocess.STDOUT,
                                stdout=subprocess.PIPE,text=True)
        if result.returncode:
            raise RuntimeError(f'Could not prepare the {name} runtime: {result.stdout.strip()}')
    env={**os.environ,'PATH':str(Path(os.environ['SystemRoot'])/'System32'),'ORVYN_HOME':str(target),'ORVYN_DATA':str(target/'data'),'ORVYN_MODELS':str(target/'models/cache')}
    subprocess.run([target/'.venv/Scripts/python.exe','-c','import fastapi,sqlalchemy,win32crypt; from backend.core import ROOT; print(ROOT)'],cwd=target,env=env,check=True,creationflags=0x08000000)
    (app/'runtime-location.json').write_text(json.dumps({'workspace':'engine','kind':'managed-offline-runtime'},indent=2),encoding='utf-8')
    (target/'runtime-ready.json').write_text(json.dumps({'installed':True,'python':str(python),'offline':True},indent=2))
    print('Local engine installed. Optional account connections start signed out.',flush=True)


if __name__=='__main__':
    import traceback
    app=Path(sys.argv[sys.argv.index('--app-dir')+1]);app.mkdir(parents=True,exist_ok=True)
    class Tee:
        def __init__(self,stream,log):self.stream,self.log=stream,log
        def write(self,value):self.log.write(value);self.log.flush();return self.stream.write(value)
        def flush(self):self.log.flush();self.stream.flush()
    with (app/'install-engine.log').open('w',encoding='utf-8') as log:
        original_out,original_err=sys.stdout,sys.stderr
        sys.stdout,sys.stderr=Tee(sys.stdout,log),Tee(sys.stderr,log)
        try:main()
        except Exception:traceback.print_exc();raise SystemExit(1)
        finally:sys.stdout,sys.stderr=original_out,original_err
