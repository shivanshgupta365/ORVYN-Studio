import pytest
from backend.core import DATA,save,write_json,read_json
from backend.film_review import inspect,review,CHECKS,digest
from backend.studio_document import uid,Conflict


def film(native=True):
    id=uid();folder=DATA/'projects'/id;export=folder/'exports'/uid();export.mkdir(parents=True)
    save('projects',id,{'id':id,'title':'Review test','scenes':[]})
    shots=[]
    for i in range(2):
        source=folder/f'shot{i}';source.mkdir();write_json(source/'motion-inspection.json',{'near_static':False})
        clip=export/f'scene-{i}.mp4';clip.write_bytes(f'unit test bytes {i}'.encode())
        shots.append({'scene':str(i),'source':str(source),'duration':5,'kind':'AI motion at native 24 fps', 'sha256':digest(clip)})
    write_json(export/'quality.json',{'scenes':shots,'motion_timing':'native' if native else 'legacy_fit'})
    write_json(export/'render-snapshot.json',{'scenes':[{'id':str(i),'motion':'A complete action'} for i in range(2)]})
    write_json(folder/'latest-export.json',{'path':str((export/'film.mp4').relative_to(DATA))})
    return id,export


def test_approval_requires_each_shot_and_detects_changed_bytes():
    id,export=film();state=inspect(id)
    request={'render_token':state['render_token'],'index':0,'decision':'approved','checks':dict.fromkeys(CHECKS,True),'notes':'Reviewed'}
    assert review(id,request)['status']=='pending'
    assert review(id,{**request,'index':1})['status']=='approved'
    assert read_json(export/'quality.json')['animation_ready']
    (export/'scene-1.mp4').write_bytes(b'changed')
    with pytest.raises(ValueError,match='changed'):review(id,request)


def test_legacy_static_incomplete_and_stale_review_rejected():
    id,export=film();state=inspect(id)
    request={'render_token':state['render_token'],'index':0,'decision':'approved','checks':{},'notes':''}
    with pytest.raises(ValueError,match='every'):review(id,request)
    with pytest.raises(Conflict):review(id,{**request,'render_token':'0'*64})
    write_json(export.parent.parent/'shot0/motion-inspection.json',{'near_static':True})
    with pytest.raises(ValueError,match='near-static'):review(id,{**request,'checks':dict.fromkeys(CHECKS,True)})
    assert review(id,{**request,'decision':'rejected'})['status']=='needs_correction'
    id,export=film(False);state=inspect(id)
    with pytest.raises(ValueError,match='Legacy'):review(id,{**request,'render_token':state['render_token'],'checks':dict.fromkeys(CHECKS,True)})
