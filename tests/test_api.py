import io
import os
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from backend.main import app
from backend.core import DATA,save,get,safe_path
from backend.pipeline import Pipeline,stamp

@pytest.fixture
def client():
    with TestClient(app,headers={'Authorization':'Bearer test-session'}) as c:yield c

def project():return dict(title='Persistence test',script='A glowing egg cracks.',scenes=[dict(id='scene_1',prompt='A glowing dragon egg',narration='Hello.')])

def test_requires_local_session():
    with TestClient(app) as c:
        assert c.get('/projects').status_code==401
        assert c.get('/health').status_code==200
        assert c.post('/projects',json=project(),headers={'Origin':'https://example.com'}).status_code==401

def test_project_validation_and_persistence(client):
    assert client.post('/projects',json={**project(),'script':''}).status_code==422
    assert client.post('/projects',json={**project(),'language':'Hindi'}).status_code==422
    assert client.post('/projects',json={**project(),'voice':'invented'}).status_code==422
    assert client.post('/projects',json={**project(),'video_engine':'invented'}).status_code==422
    p=client.post('/projects',json=project()).json()
    assert get('projects',p['id'])['script']=='A glowing egg cracks.'
    assert any(x['id']==p['id'] for x in client.get('/projects').json())
    edited={**project(),'voice':'qwen_ryan','camera_preset':'overhead','enhance':True,'video_engine':'ltx','music':True}
    updated=client.put('/projects/'+p['id'],json=edited)
    assert updated.status_code==200
    assert updated.json()['voice']=='qwen_ryan'
    assert updated.json()['enhance'] is True
    stored=get('projects',p['id'])
    assert stored['video_engine']=='ltx' and stored['music'] is True

def test_upload_and_traversal(client):
    assert client.post('/assets',files={'file':('fake.png',b'not an image')}).status_code==422
    buf=io.BytesIO();Image.new('RGB',(30,40)).save(buf,format='PNG')
    r=client.post('/assets',files={'file':('../../outside.png',buf.getvalue(),'image/png')})
    assert r.status_code==200
    assert r.json()['path'].startswith('references')
    with pytest.raises(ValueError):safe_path('../outside')
    assert client.get('/media/references/not-present.png').status_code==404

def test_restart_marks_active_job_interrupted():
    save('jobs','restart-test',dict(id='restart-test',project='p',state='running'),'p')
    Pipeline()
    assert get('jobs','restart-test')['state']=='interrupted'

def test_missing_project_and_job(client):
    assert client.post('/projects/missing/generate',json={}).status_code==404
    assert client.post('/jobs/missing/cancel').status_code==404

def test_subtitle_millisecond_rounding():
    assert stamp(59.9996)=='00:01:00,000'
    assert stamp(3661.125)=='01:01:01,125'

def test_local_story_drafting(client):
    assert client.post('/storyboard/draft',json={'script':' '}).status_code==422
    result=client.post('/storyboard/draft',json={'script':'An egg glows. A dragon hatches. It sneezes a flame.'}).json()
    assert result['method']=='local_sentence_draft'
    assert len(result['scenes'])==3
    assert result['scenes'][1]['prompt']=='A dragon hatches.'
    assert client.post('/projects',json={**project(),'scenes':result['scenes']}).status_code==200
