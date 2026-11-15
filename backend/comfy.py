"""Only built-in nodes; graphs are checked against live object_info before submission."""
import json
import subprocess
import time
import uuid
import threading
import psutil
import websocket
from pathlib import Path
import requests
from .core import ROOT, MODELS, DATA, require_resources, resources
from .styles import prompts

URL='http://127.0.0.1:8188'

class NodeTimings:
    """Wall-clock stage timing from actual ComfyUI execution websocket events."""
    def __init__(self,client,graph):
        self.graph=graph;self.timings=[];self.active=None;self.started=None;self.progress=None;self.done=threading.Event()
        self.ws=websocket.create_connection('ws://127.0.0.1:8188/ws?clientId='+client,timeout=1,origin=URL)
        self.thread=threading.Thread(target=self.listen,daemon=True);self.thread.start()
    def listen(self):
        while not self.done.is_set():
            try:
                raw=self.ws.recv()
                if not isinstance(raw,str):continue
                event=json.loads(raw)
                if event.get('type')=='executing':
                    now=time.perf_counter()
                    if self.active is not None:self.timings.append({'node':self.active,'type':self.graph.get(self.active,{}).get('class_type'),'seconds':round(now-self.started,3)})
                    self.active=event['data'].get('node');self.started=now;self.progress=None
                elif event.get('type')=='progress':
                    self.progress=(event['data'].get('value'),event['data'].get('max'))
            except websocket.WebSocketTimeoutException:continue
            except (websocket.WebSocketException,OSError,ValueError):break
    def close(self):
        self.done.set();self.ws.close();self.thread.join(timeout=2)

class Comfy:
    def __init__(self): self.process=None; self.log=None;self.video_mode=False
    def start(self):
        if self.process and self.process.poll() is None: return
        require_resources(True)
        # Refuse to interfere with a ComfyUI instance that ORVYN does not own.
        try:
            requests.get(URL+'/system_stats',timeout=1)
        except requests.ConnectionError: pass
        else: raise RuntimeError('Port 8188 already in use. Close the other ComfyUI service first.')
        config={'orvyn':{'base_path':str(MODELS),'checkpoints':'sdxl\nltx','diffusion_models':'wan22/split_files/diffusion_models\nace/split_files/diffusion_models','text_encoders':'wan22/split_files/text_encoders\nltx\nace/split_files/text_encoders','vae':'wan22/split_files/vae\nace/split_files/vae'}}
        import yaml
        cfg=ROOT/'runtime/comfy-models.yaml';cfg.write_text(yaml.safe_dump(config))
        self.log=(DATA/'comfy.log').open('a',encoding='utf-8')
        # On 16 GB machines pinned offload buffers can consume nearly all spare RAM.
        # The installed ComfyUI supports disk-backed loading on the local NVMe drive.
        precision=['--disable-pinned-memory','--disable-async-offload','--fast-disk'] if psutil.virtual_memory().total<=20*1024**3 else []
        import os
        offline={**os.environ,'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1'}
        self.process=subprocess.Popen([str(ROOT/'.venv-comfy/Scripts/python.exe'),str(ROOT/'runtime/ComfyUI/main.py'),'--listen','127.0.0.1','--port','8188','--lowvram','--reserve-vram','1.0','--offline','--disable-auto-launch','--disable-all-custom-nodes','--extra-model-paths-config',str(cfg),'--output-directory',str(DATA/'comfy-output'),*precision],cwd=ROOT/'runtime/ComfyUI',env=offline,stdout=self.log,stderr=subprocess.STDOUT,creationflags=0x08000000)
        for _ in range(180):
            if self.process.poll() is not None: raise RuntimeError('ComfyUI failed to start; see data/comfy.log')
            try:
                r=requests.get(URL+'/object_info',timeout=2);r.raise_for_status();self.info=r.json();return
            except requests.RequestException: time.sleep(1)
        self.stop();raise RuntimeError('ComfyUI startup timed out')
    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.process=None
        if self.log:self.log.close();self.log=None
    def run(self,graph,cancel,report):
        self.start()
        client=str(uuid.uuid4());events=NodeTimings(client,graph)
        try:
            outputs,metrics=self.submit(graph,cancel,report,client,events)
            metrics['node_wall_times']=events.timings
            return outputs,metrics
        finally:events.close()
    def submit(self,graph,cancel,report,client,events=None):
        for node in graph.values():
            if node['class_type'] not in self.info: raise RuntimeError(f"Unsupported installed ComfyUI node: {node['class_type']}")
        r=requests.post(URL+'/prompt',json={'prompt':graph,'client_id':client},timeout=30)
        if r.status_code!=200: raise RuntimeError(f'Workflow validation failed: {r.text[:4000]}')
        prompt_id=r.json()['prompt_id'];started=time.time();peak_ram=0;peak_gpu=0;peak_process=0
        while time.time()-started<7200:
            if cancel.is_set():
                requests.post(URL+'/interrupt',json={},timeout=5)
                raise InterruptedError('Render cancelled')
            h=requests.get(URL+'/history/'+prompt_id,timeout=15).json().get(prompt_id)
            if h:
                if h.get('status',{}).get('status_str')=='error': raise RuntimeError(json.dumps(h['status'],ensure_ascii=True)[-5000:])
                if h.get('status',{}).get('completed'):
                    return h['outputs'],dict(seconds=round(time.time()-started,2),peak_system_used_gb=peak_ram,peak_gpu_used_mb=peak_gpu,peak_process_rss_mb=peak_process,resource_sample_seconds=3,prompt_id=prompt_id,workflow=graph)
            stats=resources();peak_ram=max(peak_ram,stats['ram_used_gb']);peak_gpu=max(peak_gpu,stats['gpu'].get('used_mb',0))
            if self.process:
                parent=psutil.Process(self.process.pid)
                try:rss=sum(p.memory_info().rss for p in [parent,*parent.children(recursive=True)])
                except psutil.NoSuchProcess:rss=parent.memory_info().rss
                peak_process=max(peak_process,round(rss/1024**2,1))
            node=graph.get(events.active,{}).get('class_type','') if events else ''
            label={'KSampler':'Sampling motion or image','SamplerCustomAdvanced':'Sampling motion','VAEDecodeTiled':'Decoding video in tiles','VAEDecodeAudio':'Decoding audio','CLIPTextEncode':'Encoding art direction','TextEncodeAceStepAudio1.5':'Composing musical structure','SaveImage':'Saving frames','Wan22ImageToVideoLatent':'Preparing reference frame'}.get(node,'Loading local model')
            progress=events.progress if events else None
            detail=f' · {progress[0]}/{progress[1]}' if progress and progress[1] else ''
            report(f'{label}{detail} · {int(time.time()-started)}s')
            time.sleep(3)
        self.stop();raise TimeoutError('Inference exceeded two hours; scene checkpoint preserved')
    def image(self,scene,style,aspect,cancel,report,camera='auto'):
        self.video_mode=False
        w,h={'9:16':(576,1024),'16:9':(1024,576),'1:1':(768,768)}[aspect]
        direction=prompts(scene,style,camera)
        g={
            '1':{'class_type':'CheckpointLoaderSimple','inputs':{'ckpt_name':'sd_xl_base_1.0.safetensors'}},
            '2':{'class_type':'CLIPTextEncode','inputs':{'clip':['1',1],'text':direction['positive']}},
            '3':{'class_type':'CLIPTextEncode','inputs':{'clip':['1',1],'text':direction['negative']}},
            '4':{'class_type':'EmptyLatentImage','inputs':{'width':w,'height':h,'batch_size':1}},
            '5':{'class_type':'KSampler','inputs':{'model':['1',0],'positive':['2',0],'negative':['3',0],'latent_image':['4',0],'seed':scene['seed'],'steps':20,'cfg':7.0,'sampler_name':'euler','scheduler':'normal','denoise':1.0}},
            '6':{'class_type':'VAEDecode','inputs':{'samples':['5',0],'vae':['1',2]}},
            '7':{'class_type':'SaveImage','inputs':{'images':['6',0],'filename_prefix':'orvyn/keyframe'}}}
        outputs,metrics=self.run(g,cancel,report)
        metrics['art_direction']=direction
        f=outputs['7']['images'][0]
        return DATA/'comfy-output'/f['subfolder']/f['filename'],metrics
    def video(self,scene,image,aspect,cancel,report,recovery=False,style='Fantasy anime',camera='auto',frames=73,resolution=None,steps=30,prompt_override=None):
        self.video_mode=True
        self.start()
        direction=prompts(scene,style,camera)
        if prompt_override is not None:
            direction['motion']=prompt_override
            direction['motion_source']='explicit continuous shot direction'
        with Path(image).open('rb') as f:
            r=requests.post(URL+'/upload/image',files={'image':(f'{uuid.uuid4().hex}.png',f,'image/png')},timeout=30);r.raise_for_status();im=r.json()
        w,h={'9:16':(704,1280),'16:9':(1280,704),'1:1':(960,960)}[aspect]
        if resolution:w,h=resolution
        # Connections and nodes transcribed from official 5B workflow, not the 14B graph.
        g={
            '37':{'class_type':'UNETLoader','inputs':{'unet_name':'wan2.2_ti2v_5B_fp16.safetensors','weight_dtype':'default'}},
            '38':{'class_type':'CLIPLoader','inputs':{'clip_name':'umt5_xxl_fp8_e4m3fn_scaled.safetensors','type':'wan','device':'default'}},
            '39':{'class_type':'VAELoader','inputs':{'vae_name':'wan2.2_vae.safetensors'}},
            '48':{'class_type':'ModelSamplingSD3','inputs':{'model':['37',0],'shift':8.0}},
            '6':{'class_type':'CLIPTextEncode','inputs':{'clip':['38',0],'text':direction['motion']}},
            '7':{'class_type':'CLIPTextEncode','inputs':{'clip':['38',0],'text':direction['negative']+', static'}},
            '57':{'class_type':'LoadImage','inputs':{'image':im['name']}},
            '55':{'class_type':'Wan22ImageToVideoLatent','inputs':{'vae':['39',0],'start_image':['57',0],'width':w,'height':h,'length':33 if recovery else frames,'batch_size':1}},
            '3':{'class_type':'KSampler','inputs':{'model':['48',0],'positive':['6',0],'negative':['7',0],'latent_image':['55',0],'seed':scene['seed'],'steps':steps,'cfg':5.0,'sampler_name':'uni_pc','scheduler':'simple','denoise':1.0}},
            '59':{'class_type':'SaveLatent','inputs':{'samples':['3',0],'filename_prefix':'orvyn/wan-latent'}},
            '8':{'class_type':'VAEDecodeTiled','inputs':{'samples':['3',0],'vae':['39',0],'tile_size':512,'overlap':128,'temporal_size':32,'temporal_overlap':8}},
            '60':{'class_type':'SaveImage','inputs':{'images':['8',0],'filename_prefix':'orvyn/frames'}}}
        outputs,metrics=self.run(g,cancel,report)
        metrics['art_direction']=direction
        metrics.update(source_width=w,source_height=h,source_frames=len(outputs['60']['images']),source_fps=24,recovery=recovery)
        return [DATA/'comfy-output'/f['subfolder']/f['filename'] for f in outputs['60']['images']],metrics
