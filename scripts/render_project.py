"""Repeatable local render diagnostic; GUI acceptance is recorded separately."""
import argparse,json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.core import get,records
from backend.pipeline import Pipeline
p=argparse.ArgumentParser();p.add_argument('project');p.add_argument('--action',choices=['image','render'],default='render');a=p.parse_args()
if any(j['state'] in ('queued','running') for j in records('jobs')):raise RuntimeError('An inference job is already active')
project=get('projects',a.project)
if not project:raise RuntimeError('Project not found')
job=Pipeline().launch(project,a.action)
while True:
    result=get('jobs',job['id'])
    if result['state'] in ('completed','failed','cancelled'):
        print(json.dumps(result,indent=2));sys.exit(0 if result['state']=='completed' else 1)
    time.sleep(2)
