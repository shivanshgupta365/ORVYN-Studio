import copy
import threading
import pytest
from backend.core import DATA
from backend import studio_ai,studio_assembly
from backend.studio_document import (Asset,Clip,ProjectDocument,EditProposal,put,read,commit,restore,
                                    apply_operations,conversation,update_proposal,Conflict)


@pytest.fixture
def footage():
    file=DATA/'assembly-fixture.mp4';file.write_bytes(b'test metadata only')
    return put('assets',Asset(name='Interview café',original_name=file.name,path=file.name,sha256='b'*64,size=23,
        kind='video',duration=12,has_audio=True,scenes=[{'start':0,'end':6},{'start':6,'end':12}],
        transcript=[{'start':0,'end':6,'text':'We built a small dragon.'},{'start':6,'end':12,'text':'It found its way home.'}]).model_dump())


def test_rough_cut_one_transaction_source_audio_and_undo(footage):
    doc=commit(ProjectDocument(title='First cut').model_dump())
    options=studio_assembly.candidates(doc,{'asset_ids':[footage['id']]})
    plan=studio_assembly.AssemblyPlan(summary='Home then introduction',selections=[o['id'] for o in reversed(options)])
    ops=studio_assembly.operations(doc,plan,options,12)
    candidate=apply_operations(doc,ops)
    picture=candidate['timeline']['tracks'][0]['clips'];audio=candidate['timeline']['tracks'][1]['clips']
    assert [(c['start'],c['source_in'],c['duration'],c['volume']) for c in picture]==[(0,6,144,0),(144,0,144,0)]
    assert [(c['start'],c['source_in'],c['duration'],c['volume']) for c in audio]==[(0,6,144,1),(144,0,144,1)]
    saved=commit(candidate,doc['revision'],'Assemble')
    restored=restore(doc['id'],0,saved['revision'])
    assert restored['asset_ids']==[] and not restored['timeline']['tracks'][0]['clips']


def test_reject_hallucinated_duplicate_overlong_or_unanalyzed_sources(footage):
    doc=commit(ProjectDocument(title='Reject invalid').model_dump())
    available=studio_assembly.candidates(doc,{'asset_ids':[footage['id']]})
    for selections,limit in [(['invented'],30),([available[0]['id']]*2,30),([a['id'] for a in available],4)]:
        with pytest.raises(ValueError):studio_assembly.operations(doc,studio_assembly.AssemblyPlan(summary='Invalid',selections=selections),available,limit)
    with pytest.raises(ValueError):studio_assembly.candidates({**doc,'editing_mode':'scene'},{'asset_ids':[footage['id']]})
    put('assets',{**footage,'scenes':[]})
    with pytest.raises(ValueError):studio_assembly.candidates(doc,{'asset_ids':[footage['id']]})
    assert read('documents',doc['id'])==doc


def test_search_returns_measured_transcript_offsets(footage):
    matches=studio_assembly.search_assets('way home')
    match=next(m for m in matches if m['asset_id']==footage['id'])
    assert match['start']==6 and match['kind']=='transcript'
    assert not studio_assembly.search_assets('a purple spaceship that never existed')


def test_history_discard_and_apply_atomicity(footage):
    doc=commit(ProjectDocument(title='History').model_dump())
    proposal=put('proposals',EditProposal(project=doc['id'],base_revision=0,provider='local',explanation='Portrait',
        operations=[{'type':'canvas','width':720,'height':1280}],shared_content={'payload':{'instruction':'Make it vertical'}}).model_dump())
    updated=commit(apply_operations(doc,proposal['operations']),0,'AI edit',proposal_id=proposal['id'])
    message=conversation(doc['id'])[0]
    assert message['status']=='applied' and message['applied_revision']==1 and message['prompt']=='Make it vertical'
    with pytest.raises(Conflict):update_proposal(proposal['id'],status='discarded')
    with pytest.raises(Conflict):commit(updated,1,'Reapply',proposal_id=proposal['id'])
    assert read('documents',doc['id'])['revision']==1
    rejected=put('proposals',{**proposal,'id':proposal['id']+'x','base_revision':1})
    update_proposal(rejected['id'],status='discarded')
    with pytest.raises(Conflict):commit(updated,1,'Discarded apply',proposal_id=rejected['id'])
    assert conversation(doc['id'])[-1]['status']=='discarded'


def test_cloud_rough_cut_requires_current_content_hash(footage,monkeypatch):
    doc=commit(ProjectDocument(title='Consent').model_dump())
    request={'prompt':'A story about the dragon','task':'rough_cut','asset_ids':[footage['id']],
             'target_duration':12,'provider':'api_key','model':'test','consent':True}
    sharing=studio_ai.sharing_preview(doc,request)
    called=[]
    def complete(*args,**kwargs):
        called.append(args)
        return {'summary':'Measured source dialogue','selections':[c['id'] for c in sharing['payload']['candidates']]}
    monkeypatch.setattr(studio_ai,'complete',complete)
    with pytest.raises(ValueError):studio_ai.propose(doc,{**request,'shared_hash':'stale'},threading.Event(),lambda *a:None)
    assert not called
    proposal=studio_ai.propose(doc,{**request,'shared_hash':sharing['hash']},threading.Event(),lambda *a:None)
    assert proposal['shared_content']['mode']=='text_only' and len(called)==1
    assert read('documents',doc['id'])==doc
