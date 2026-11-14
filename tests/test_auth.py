import pytest
from backend.auth import chatgpt

def test_callback_requires_pending_state():
    chatgpt.pending=None
    with pytest.raises(ValueError,match='state'):chatgpt.callback({'state':'invented','code':'not-a-real-code'})

def test_no_network_planning_without_consent():
    with pytest.raises(ValueError,match='consent'):chatgpt.plan('A story','Anime','not-selected',False)

def test_credentials_are_dpapi_encrypted(tmp_path,monkeypatch):
    monkeypatch.setattr(chatgpt,'path',tmp_path/'test-credentials.dpapi')
    payload={'accounts':{'test':{'access_token':'test-only-not-a-real-secret'}},'active':'test'}
    chatgpt.write(payload)
    assert b'test-only-not-a-real-secret' not in chatgpt.path.read_bytes()
    assert chatgpt.read()==payload
    chatgpt.write({'accounts':{},'active':None})
