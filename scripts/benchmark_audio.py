import argparse
import json
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.pipeline import Pipeline
from backend.core import records
p=argparse.ArgumentParser();p.add_argument('model',choices=['kokoro','qwen','whisper','sdxl','wan22','ltx','ace','realesrgan']);a=p.parse_args()
pipeline=Pipeline()
if any(j['state'] in ('running','queued') for j in records('jobs')):raise RuntimeError('Another job is active; use the desktop queue')
job=pipeline.launch_benchmark(a.model)
while True:
    result=next(j for j in records('jobs') if j['id']==job['id'])
    if result['state'] in ('completed','failed','cancelled'):
        print(json.dumps(result,indent=2));sys.exit(0 if result['state']=='completed' else 1)
    time.sleep(2)
