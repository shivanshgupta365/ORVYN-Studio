"""Actual offline assistant + compiler acceptance on managed imported footage."""
import os,sys,threading,time,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ['ORVYN_DATA']=str(Path.home()/'AppData/Local/ORVYN Studio/engine/data')
sys.path.insert(0,str(ROOT))
from backend.core import DATA,write_json
from backend.studio_document import ProjectDocument,commit,read,apply_operations,update_proposal,restore,conversation
from backend.studio_ai import propose
from backend.studio_render import render
source=read('assets','f7f2c1eba5f14d529f56ef3b8f5c2745')
doc=commit(ProjectDocument(title='Rough cut · local AI acceptance').model_dump())
request={'prompt':'Use the dragon story dialogue to build a short sequence in the original story order. Include its introduction and the ending. Use all source ranges if they fit.',
         'provider':'local','task':'rough_cut','asset_ids':[source['id']],'target_duration':15}
started=time.time();cancel=threading.Event()
proposal=propose(doc,request,cancel,lambda *a:print(a[0],flush=True))
candidate=apply_operations(doc,proposal['operations'])
preview=render(candidate,DATA/'studio'/doc['id']/'proposals'/proposal['id'],cancel,lambda *a:print(a[0],flush=True),preview=True)
update_proposal(proposal['id'],preview=preview)
saved=commit(candidate,doc['revision'],'AI: '+proposal['explanation'],proposal_id=proposal['id'])
undone=restore(doc['id'],0,saved['revision'])
redone=restore(doc['id'],saved['revision'],undone['revision'])
assert not undone['timeline']['tracks'][0]['clips']
assert redone['timeline']==saved['timeline']
receipt={'actual_local_inference':True,'desktop_test':False,'project':doc['id'],'proposal':proposal,
         'preview':preview,'undo_redo_passed':True,'conversation':conversation(doc['id']),
         'seconds':time.time()-started,'picture_clips':saved['timeline']['tracks'][0]['clips']}
write_json(ROOT/'reports/rough-cut-acceptance.json',receipt)
print(json.dumps({'project':doc['id'],'seconds':receipt['seconds'],'clips':len(receipt['picture_clips']),'preview':preview['output']}),flush=True)
