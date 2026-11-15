"""Isolated local speech and transcription process; no inference network access."""
import argparse
import json
import os
import time
import threading
import re
from pathlib import Path
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'

def main():
    p=argparse.ArgumentParser();p.add_argument('request');a=p.parse_args()
    req=json.loads(Path(a.request).read_text(encoding='utf-8'))
    import psutil
    peaks={'process_rss_mb':0,'system_used_gb':0};monitor_done=threading.Event()
    def monitor():
        while not monitor_done.wait(.5):
            peaks['process_rss_mb']=max(peaks['process_rss_mb'],round(psutil.Process().memory_info().rss/1024**2,1))
            peaks['system_used_gb']=max(peaks['system_used_gb'],round(psutil.virtual_memory().used/1024**3,2))
    threading.Thread(target=monitor,daemon=True).start()
    import numpy as np
    import soundfile as sf
    import torch
    torch.set_num_threads(4)
    start=time.time();root=Path(req['models']);out=Path(req['output'])
    if req['task']=='kokoro':
        import spacy
        if not spacy.util.is_package('en_core_web_sm'):
            raise RuntimeError('Offline English language data missing. Run the installer before synthesis.')
        from kokoro import KModel,KPipeline
        model=KModel(config=str(root/'kokoro/config.json'),model=str(root/'kokoro/kokoro-v1_0.pth')).eval()
        language=req.get('language','English')
        speaker=req.get('speaker','hf_alpha' if language in ('Hindi','Hinglish') else 'af_heart')
        if speaker not in ('af_heart','hf_alpha','hf_beta','hm_omega','hm_psi'):raise ValueError('Unsupported Kokoro voice')
        voice_root='hindi-voices' if speaker.startswith('h') else 'kokoro'
        voice=torch.load(root/voice_root/'voices'/f'{speaker}.pt',map_location='cpu',weights_only=True)
        parts=[(req['text'],'h' if language=='Hindi' else 'a')]
        if language=='Hinglish':
            parts=[(s,'h' if re.search(r'[\u0900-\u097f]',s) else 'a') for s in re.findall(r'[\u0900-\u097f][\u0900-\u097f\s,।!?]*|[^\u0900-\u097f]+',req['text']) if s.strip()]
        pipes={code:KPipeline(lang_code=code,model=model,device='cpu') for _,code in parts}
        chunks=[result.audio.numpy() for text,code in parts for result in pipes[code](text,voice=voice,speed=1.0)]
        if not chunks:raise RuntimeError('Speech engine returned no audio')
        audio=np.concatenate(chunks);sf.write(out,audio,24000)
        result=dict(engine='kokoro',seconds=time.time()-start,duration=len(audio)/24000,peak=float(np.max(np.abs(audio))),sample_rate=24000,language=language,speaker=speaker)
    elif req['task']=='whisper':
        from faster_whisper import WhisperModel
        model=WhisperModel(str(root/'whisper'),device='cpu',compute_type='int8',cpu_threads=4,local_files_only=True)
        segments,info=model.transcribe(req['input'],language=req.get('language','en'),beam_size=5,word_timestamps=True)
        result=dict(engine='whisper',segments=[dict(start=s.start,end=s.end,text=s.text,words=[dict(start=w.start,end=w.end,text=w.word) for w in s.words or []]) for s in segments],seconds=time.time()-start)
    elif req['task']=='qwen':
        from qwen_tts import Qwen3TTSModel
        model=Qwen3TTSModel.from_pretrained(str(root/'qwen'),device_map='cuda:0',dtype=torch.bfloat16,attn_implementation='sdpa')
        speakers=model.get_supported_speakers()
        voice=req.get('speaker','ryan')
        if voice not in speakers:raise ValueError('Unsupported Qwen speaker')
        torch.manual_seed(42)
        sampling=req.get('do_sample',True)
        token_limit=min(2048,max(256,len(req['text'].split())*12+128))
        wavs,sr=model.generate_custom_voice(text=req['text'],language='English',speaker=voice,do_sample=sampling,subtalker_dosample=sampling,max_new_tokens=token_limit)
        sf.write(out,wavs[0],sr)
        result=dict(engine='qwen',seconds=time.time()-start,speakers=speakers,speaker=voice,duration=len(wavs[0])/sr,sample_rate=sr,do_sample=sampling,seed=42,peak_gpu_allocated_mb=torch.cuda.max_memory_allocated()/1024**2)
    else:raise ValueError('Unsupported audio task')
    monitor_done.set();result['sampled_memory_peaks']=peaks
    Path(str(out)+'.json').write_text(json.dumps(result,indent=2),encoding='utf-8')

if __name__=='__main__':main()
