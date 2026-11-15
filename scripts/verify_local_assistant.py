"""Real visual analysis, compound commands and shot planning with egress checks."""
import ipaddress
import json
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import psutil
import requests
from backend.core import DATA,write_json
from backend.studio_document import read,ProjectDocument,Clip
from backend.studio_ai import propose,visual_search
from backend.studio_media import analyze
from backend.production import plan

cancel=threading.Event();done=threading.Event();connections=[];http_hosts=[]
original=requests.sessions.Session.request
def guarded(self,method,url,*args,**kwargs):
    host=urlparse(url).hostname;http_hosts.append(host)
    if host not in ('127.0.0.1','localhost','::1'):raise RuntimeError('Local acceptance attempted external HTTP: '+str(host))
    return original(self,method,url,*args,**kwargs)
requests.sessions.Session.request=guarded
def monitor():
    while not done.wait(.2):
        for process in [psutil.Process()]+psutil.Process().children(recursive=True):
            try:
                for connection in process.net_connections(kind='inet'):
                    if connection.raddr:
                        item={'process':process.name(),'remote':connection.raddr.ip}
                        if item not in connections:connections.append(item)
            except (psutil.AccessDenied,psutil.NoSuchProcess):pass
threading.Thread(target=monitor,daemon=True).start()
report={'checks':[]};output=ROOT/'reports/local-assistant-extended.json'
def save():write_json(output,report)
def check(name,work):
    start=time.time()
    try:result=work();record={'name':name,'status':'passed','result':result}
    except Exception as exc:record={'name':name,'status':'failed','error':str(exc)}
    record['seconds']=time.time()-start;report['checks'].append(record);save();print(name+': '+record['status'],flush=True)

document=read('documents','7902a09de8e04281b0e86a643d51b3e5')
asset_id=document['asset_ids'][0];clip=document['timeline']['tracks'][0]['clips'][0]['id']
check('transcript_and_scene_analysis',lambda:analyze(asset_id,cancel,lambda *a:None))
def compound(prompt,expected):
    value=propose(document,{'prompt':prompt,'provider':'local','selected_clip':clip},cancel,lambda *a:None)
    kinds=[operation['type'] for operation in value['operations']]
    if not all(kind in kinds for kind in expected):raise ValueError('Missing expected operation: '+json.dumps(value['operations']))
    if '1.5x' in prompt:
        changes={k:v for op in value['operations'] for k,v in op.get('changes',{}).items()}
        if changes.get('speed')!=1.5 or changes.get('volume')!=.5:raise ValueError('Compound speed/volume values incomplete: '+str(changes))
    return value
check('compound_vertical_title',lambda:compound('Make the canvas vertical and add a title reading A Small Beginning for the first two seconds.',['canvas','add_clip']))
check('compound_speed_volume',lambda:compound('Set the selected clip speed to 1.5x and its volume to 50 percent.',['update_clip']))
check('compound_pauses_captions',lambda:compound('Remove long silent pauses from the selected clip and add captions from its speech.',['add_clip','remove_range']))
asset=read('assets',asset_id)
check('vision_dragon',lambda:visual_search(document,{'prompt':'Which frames show a dragon? Describe visible subjects.','provider':'local','selected_frames':[s['path'] for s in asset.get('stills',[])[:2]]},cancel,lambda *a:None))
check('shot_planner',lambda:plan('A young woman finds a lost orange kitten outside a rainy bookstore. She brings it inside, dries it with a towel, and gives it a warm place beside the window.','Cinematic drama',cancel,lambda *a:None,30))
done.set();report['network']={'http_hosts':sorted(set(http_hosts)),'observed_connections':connections,
    'external_connections':[item for item in connections if not ipaddress.ip_address(item['remote']).is_loopback],
    'scope':'Actual inference HTTP is restricted to loopback; child socket endpoints sampled every 200ms. Not an OS firewall audit.'}
save()
if report['network']['external_connections'] or any(c['status']!='passed' for c in report['checks']):sys.exit(1)
