import json
from pathlib import Path
from backend.core import read_json, write_json

def test_report_read_recovers_from_transient_windows_sharing_lock(tmp_path, monkeypatch):
    report=tmp_path/'benchmark.json'
    write_json(report,{'status':'inference_passed'})
    original=Path.read_text
    attempts=[]
    def read(path,*args,**kwargs):
        if path==report:
            attempts.append(1)
            if len(attempts)==1:raise PermissionError('Windows sharing lock')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',read)
    assert read_json(report)=={'status':'inference_passed'}
    assert len(attempts)==2
