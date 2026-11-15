"""Persistent jobs and cooperative resource leases at model-stage boundaries."""
import contextlib
import copy
import os
import threading
import time
import uuid
from pathlib import Path
import psutil
from filelock import FileLock, Timeout
from .core import DATA, save, get, records, write_json, read_json, resources

_condition = threading.Condition()
_waiting = []
_active = None
_tasks = {}
_cpu_active = {}
_settings = DATA / 'scheduler.json'


def priority():
    return read_json(_settings).get('priority', 'editing') if _settings.exists() else 'editing'


def set_priority(value):
    if value not in ('editing', 'rendering'):
        raise ValueError('Choose editing or rendering priority')
    with _condition:
        write_json(_settings, {'priority': value})
        _condition.notify_all()
    return status()


def status():
    with _condition:
        return {'priority': priority(), 'active': copy.deepcopy(_active),
                'waiting': [{k: v for k, v in w.items() if k != 'event'} for w in _waiting],
                'cpu':list(_cpu_active.values()),
                'switch_at': 'Next completed model stage'}


@contextlib.contextmanager
def lease(kind='editing', label='Local AI', cancel=None, min_ram_gb=2.5, min_vram_mb=0):
    """One heavy inference process at a time, including across app instances."""
    global _active
    cancel = cancel or threading.Event()
    item = dict(id=uuid.uuid4().hex, kind=kind, label=label, queued=time.time(),requirements={'exclusive_gpu':True,'min_available_ram_gb':min_ram_gb,'min_available_vram_mb':min_vram_mb})
    gpu_checked=0;gpu_free=0
    # All data roots and installed instances on this Windows account share the GPU.
    resource_root = Path(os.environ.get('ORVYN_RESOURCE_DIR', str(Path(os.environ.get('LOCALAPPDATA', str(DATA))) / 'ORVYN' / 'resources')))
    resource_root.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(resource_root / 'inference.lock'))
    acquired = False
    with _condition:
        _waiting.append(item)
    try:
        while not acquired:
            if cancel.is_set():
                raise InterruptedError('Job cancelled while waiting for resources')
            with _condition:
                preferred = priority()
                ordered = sorted(_waiting, key=lambda x: (x['kind'] != preferred, x['queued']))
                if _active is None and ordered[0]['id'] == item['id']:
                    if min_vram_mb and time.monotonic()-gpu_checked>2:
                        gpu=resources()['gpu'];gpu_checked=time.monotonic()
                        if not gpu:raise RuntimeError('NVIDIA GPU diagnostics are unavailable. Check the driver before generation.')
                        gpu_free=gpu['total_mb']-gpu['used_mb']
                    enough_ram=psutil.virtual_memory().available >= min_ram_gb * 1024 ** 3
                    enough_gpu=not min_vram_mb or gpu_free>=min_vram_mb
                    item['waiting_for']='Available RAM' if not enough_ram else 'Available VRAM' if not enough_gpu else 'Model ownership'
                    if enough_ram and enough_gpu:
                        try:
                            lock.acquire(timeout=0)
                            acquired = True
                            _active = item
                            _waiting.remove(item)
                        except Timeout:
                            pass
                if not acquired:
                    _condition.wait(.25)
        yield
    finally:
        with _condition:
            if acquired:
                lock.release()
                _active = None
            if item in _waiting:
                _waiting.remove(item)
            _condition.notify_all()


@contextlib.contextmanager
def cpu_lease(label, cancel, min_ram_gb=.75):
    """Bound CPU encoding across installed instances while keeping model ownership separate."""
    resource_root=Path(os.environ.get('ORVYN_RESOURCE_DIR',str(Path(os.environ.get('LOCALAPPDATA',str(DATA)))/'ORVYN/resources')))
    resource_root.mkdir(parents=True,exist_ok=True)
    locks=[FileLock(str(resource_root/f'cpu-{i}.lock')) for i in range(2)]
    held=None;id=uuid.uuid4().hex
    try:
        while held is None:
            if cancel.is_set():raise InterruptedError('Cancelled while waiting for CPU resources')
            if psutil.virtual_memory().available>=min_ram_gb*1024**3:
                for lock in locks:
                    try:lock.acquire(timeout=0);held=lock;break
                    except Timeout:pass
            if held is None:cancel.wait(.25)
        with _condition:_cpu_active[id]={'id':id,'label':label,'started':time.time(),'requirements':{'cpu_threads':2,'min_available_ram_gb':min_ram_gb}}
        yield
    finally:
        if held:held.release()
        with _condition:_cpu_active.pop(id,None)


def submit(project, action, work, snapshot=None, options=None, depends_on=None):
    dependencies=list(dict.fromkeys(depends_on or []))
    if any(not get('jobs',dependency) for dependency in dependencies):raise ValueError('Job dependency does not exist')
    id = uuid.uuid4().hex
    event = threading.Event()
    job = dict(id=id, project=project, action=action, state='queued', progress=0,
               created=time.time(), message='Queued', owner_pid=os.getpid(),
               owner_started=psutil.Process().create_time(), snapshot=copy.deepcopy(snapshot), options=copy.deepcopy(options or {}),depends_on=dependencies)
    save('jobs', id, job, project)
    _tasks[id] = event

    def report(message, progress=None):
        if event.is_set():
            raise InterruptedError('Job cancelled')
        job.update(state='running', message=message)
        if progress is not None:
            job['progress'] = progress
        save('jobs', id, job, project)

    def run():
        try:
            while dependencies:
                states=[get('jobs',dependency)['state'] for dependency in dependencies]
                if any(state in ('failed','cancelled','interrupted') for state in states):raise ValueError('A required job stopped. Retry its completed-stage checkpoint before this operation.')
                if all(state=='completed' for state in states):break
                if event.wait(.25):raise InterruptedError('Cancelled while waiting for required jobs')
            result = work(event, report, job)
            if event.is_set():
                raise InterruptedError('Job cancelled')
            job.update(state='completed', message='Ready', progress=100, result=result, finished=time.time())
            if isinstance(result, dict) and 'output' in result:
                job['output'] = result['output']
        except InterruptedError as e:
            job.update(state='cancelled', message=str(e), finished=time.time())
        except Exception as e:
            job.update(state='failed', message=str(e), finished=time.time())
        finally:
            save('jobs', id, job, project)
            _tasks.pop(id, None)
    threading.Thread(target=run, daemon=True, name='orvyn-' + action).start()
    return job


def cancel(id):
    event = _tasks.get(id)
    if event:
        event.set()
        return True
    return False


def stop():
    for event in list(_tasks.values()):
        event.set()
