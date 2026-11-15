"""Observe one unchanged installed desktop process; no synthetic inference evidence."""
import argparse,json,time,sqlite3,subprocess,hashlib,ipaddress
from pathlib import Path
import psutil,requests
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=3600);a=p.parse_args()
engine=Path.home()/'AppData/Local/ORVYN Studio/engine';exe=engine.parent/'orvyn-studio.exe'
apps=[x for x in psutil.process_iter(['exe']) if x.info['exe'] and Path(x.info['exe'])==exe]
assert len(apps)==1,'Start exactly one installed studio first'
app=apps[0];identity=(app.pid,app.create_time());started=time.time();samples=[]
backend_files=sorted((engine/'backend').glob('*.py'))
backend_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in backend_files}
output=ROOT/'reports/final-uninterrupted-session.json'
def publish(value):
 temporary=output.with_suffix('.writing')
 temporary.write_text(json.dumps(value,indent=2));temporary.replace(output)
receipt={'started':started,'required_seconds':a.seconds,'app_pid':app.pid,'exe_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'data':str(engine/'data'),
 'backend_sha256':backend_hashes,
 'scope':'Real installed process, local jobs, memory, health latency and sampled network connections. Samples alone do not prove absence of every short-lived connection.', 'samples':samples}
while time.time()-started<a.seconds:
 s={'elapsed':round(time.time()-started,2),'ram_available_gb':round(psutil.virtual_memory().available/1024**3,3)}
 try:
  s['same_app_process']=app.is_running() and app.create_time()==identity[1]
  descendants=app.children(recursive=True);s['owned_processes']=len(descendants)+1
  s['non_loopback_peers']=[]
  for process in descendants:
   try:
    for c in process.net_connections(kind='inet'):
     if c.raddr and not ipaddress.ip_address(c.raddr.ip).is_loopback:s['non_loopback_peers'].append({'process':process.name(),'address':c.raddr.ip,'port':c.raddr.port})
    cmd=process.cmdline()
    if 'backend.main' in cmd and '--port' in cmd:
     before=time.perf_counter();res=requests.get('http://127.0.0.1:'+cmd[cmd.index('--port')+1]+'/health',timeout=5)
     s['health_ms']=round((time.perf_counter()-before)*1000,2);s['health_ok']=res.status_code==200
   except (psutil.Error,OSError):pass
  gpu=subprocess.run(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,creationflags=0x08000000)
  s['gpu']=gpu.stdout.strip()
  with sqlite3.connect(engine/'data/orvyn.db',timeout=3) as db:
   s['jobs']=[{k:j.get(k) for k in ('id','project','action','state','message','progress')} for row in db.execute('select body from jobs where updated>?',(started,)) for j in [json.loads(row[0])]]
   s['documents']=[{'id':d['id'],'revision':d['revision']} for row in db.execute('select body from studio_documents') for d in [json.loads(row[0])]]
 except Exception as exc:s['error']=str(exc)
 samples.append(s);receipt.update(elapsed=time.time()-started,status='observing')
 publish(receipt)
 time.sleep(10)
receipt.update(elapsed=time.time()-started,status='observed_requires_activity_review',same_process_throughout=all(s.get('same_app_process') for s in samples))
receipt['backend_unchanged']=backend_hashes=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in backend_files}
publish(receipt)
print('One-hour observation complete; review real activity and failures.',flush=True)
