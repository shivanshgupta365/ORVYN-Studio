import os,tempfile
from pathlib import Path

# Establish isolation before any test module imports the database or credential store.
_root=Path(tempfile.mkdtemp(prefix='orvyn-tests-'))
os.environ['ORVYN_DATA']=str(_root/'data')
os.environ['ORVYN_MODELS']=str(_root/'models')
os.environ['ORVYN_SESSION_TOKEN']='test-session'
os.environ['ORVYN_RESOURCE_DIR']=str(_root/'resources')
