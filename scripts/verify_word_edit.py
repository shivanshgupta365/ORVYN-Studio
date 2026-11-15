"""Render a real measured word cut; fixture-free editing test, not new AI generation."""
import os,sys,threading,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ['ORVYN_DATA']=str(Path.home()/'AppData/Local/ORVYN Studio/engine/data')
sys.path.insert(0,str(ROOT))
from backend.core import DATA,read_json,write_json
from backend.studio_document import read,commit,uid,apply_operations
from backend.studio_transcript import view,propose
from backend.studio_render import render
receipt=read_json(ROOT/'reports/rough-cut-acceptance.json')
doc=copy.deepcopy(read('documents',receipt['project']));doc.update(id=uid(),title='Measured word cut · acceptance',revision=0)
doc=commit(doc)
clip=doc['timeline']['tracks'][0]['clips'][1]
words=view(doc,clip['id'])
first=next(i for i,w in enumerate(words['words']) if w['text'].lower()=='definitely')
last=first  # Preserve the sentence meaning: "It was not a chicken."
proposal=propose(doc,dict(revision=doc['revision'],clip_id=clip['id'],fingerprint=words['fingerprint'],first_word=first,last_word=last))
candidate=apply_operations(doc,proposal['operations'])
result=render(candidate,DATA/'studio'/doc['id']/'word-cut-review',threading.Event(),lambda *a:print(a[0],flush=True),preview=True)
write_json(ROOT/'reports/word-edit-acceptance.json',{'project':doc['id'],'source':'managed original and measured Whisper word timestamps',
    'new_ai_generation':False,'desktop_test':False,'proposal':proposal,'render':result,'original_document_unchanged':read('documents',doc['id'])==doc})
print('Word-cut preview decoded successfully',flush=True)
