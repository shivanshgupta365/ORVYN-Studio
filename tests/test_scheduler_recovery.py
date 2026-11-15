import threading
import time
import pytest
from backend import scheduler
from backend.core import get


def finished(id):
    for _ in range(100):
        value=get('jobs',id)
        if value['state'] in ('failed','cancelled','completed'):return value
        time.sleep(.03)
    pytest.fail('Job did not settle')


def test_dependency_order_and_failed_dependency():
    release=threading.Event();order=[]
    first=scheduler.submit('test','first',lambda *args:(release.wait(3),order.append('first')))
    second=scheduler.submit('test','second',lambda *args:order.append('second'),depends_on=[first['id']])
    assert get('jobs',second['id'])['depends_on']==[first['id']]
    release.set();assert finished(second['id'])['state']=='completed';assert order==['first','second']
    fail=scheduler.submit('test','failure',lambda *args:1/0)
    child=scheduler.submit('test','dependent',lambda *args:pytest.fail('Must not execute'),depends_on=[fail['id']])
    assert finished(child['id'])['state']=='failed'


def test_cpu_limit_and_queued_cancellation(monkeypatch):
    monkeypatch.setattr(scheduler.psutil,'virtual_memory',lambda:type('Memory',(),{'available':20*1024**3})())
    release=threading.Event();entered=[threading.Event(),threading.Event()]
    def hold(index):
        with scheduler.cpu_lease('test',threading.Event()):entered[index].set();release.wait(3)
    threads=[threading.Thread(target=hold,args=(i,)) for i in range(2)]
    for t in threads:t.start()
    try:
        assert all(e.wait(2) for e in entered)
        cancel=threading.Event();cancel.set()
        with pytest.raises(InterruptedError):
            with scheduler.cpu_lease('third',cancel):pytest.fail('CPU limit exceeded')
        assert len(scheduler.status()['cpu'])==2
    finally:
        release.set()
        for t in threads:t.join(3)
    assert scheduler.status()['cpu']==[]


def test_vram_guard_waits_for_external_gpu_use_and_can_cancel(monkeypatch):
    monkeypatch.setattr(scheduler.psutil,'virtual_memory',lambda:type('Memory',(),{'available':20*1024**3})())
    monkeypatch.setattr(scheduler,'resources',lambda:{'gpu':{'total_mb':8192,'used_mb':7000}})
    cancel=threading.Event();cancelled=[]
    def waiting():
        try:
            with scheduler.lease('rendering','VRAM test',cancel,min_vram_mb=4500):pytest.fail('Insufficient VRAM should queue')
        except InterruptedError:cancelled.append(True)
    thread=threading.Thread(target=waiting);thread.start()
    for _ in range(100):
        pending=scheduler.status()['waiting']
        if pending and pending[0].get('waiting_for')=='Available VRAM':break
        time.sleep(.01)
    assert pending[0]['waiting_for']=='Available VRAM'
    cancel.set();thread.join(3);assert cancelled==[True]
