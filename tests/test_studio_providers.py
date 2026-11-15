import json
import threading
import pytest
from backend import studio_ai


class Response:
    def __init__(self,status,events=()):self.status_code=status;self.ok=status==200;self.events=events
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def iter_lines(self):
        for event in self.events:yield b'data: '+json.dumps(event).encode()


@pytest.mark.parametrize('status',[401,403,429,500])
def test_provider_failure_is_actionable_without_fallback(monkeypatch,status):
    calls=[]
    monkeypatch.setattr(studio_ai,'api_key',lambda:'fake-unit-test-key')
    monkeypatch.setattr(studio_ai.requests,'post',lambda *a,**k:(calls.append((a,k)) or Response(status)))
    with pytest.raises(ValueError,match=str(status)):
        studio_ai.complete('api_key','test','instruction','approved text',{},threading.Event(),True)
    assert len(calls)==1
    assert calls[0][1]['json']['store'] is False
    assert calls[0][1]['json']['max_output_tokens']==2500


def test_chatgpt_plan_usage_omits_unsupported_output_limit(monkeypatch):
    monkeypatch.setattr(studio_ai.chatgpt,'access',lambda:'fake-unit-test-token')
    calls=[]
    events=[{'type':'response.output_text.delta','delta':'{"summary":"Verified","actions":[]}'},
            {'type':'response.completed'}]
    monkeypatch.setattr(studio_ai.requests,'post',lambda *a,**k:(calls.append((a,k)) or Response(200,events)))
    result=studio_ai.complete('chatgpt','test','instruction','approved',{},threading.Event(),True)
    assert result['summary']=='Verified'
    request=calls[0][1]
    assert request['json']['store'] is False and request['json']['stream'] is True
    assert 'max_output_tokens' not in request['json']


@pytest.mark.parametrize('events',[
    [{'type':'response.output_text.delta','delta':'{'}],
    [{'type':'response.incomplete'}],
    [{'type':'response.refusal.delta'}],
    [{'type':'response.output_text.delta','delta':'not json'},{'type':'response.completed'}],
])
def test_incomplete_or_malformed_provider_output_rejected(monkeypatch,events):
    monkeypatch.setattr(studio_ai,'api_key',lambda:'fake-unit-test-key')
    monkeypatch.setattr(studio_ai.requests,'post',lambda *a,**k:Response(200,events))
    with pytest.raises(ValueError):studio_ai.complete('api_key','test','instruction','approved',{},threading.Event(),True)


def test_split_scalar_time_normalization_rejects_conflicts():
    fields=dict(type='split',clip_id='clip',value=3,start=0,end=0,text='')
    assert studio_ai.Intent(**fields).start==3
    with pytest.raises(ValueError,match='Ambiguous'):studio_ai.Intent(**{**fields,'start':4})
