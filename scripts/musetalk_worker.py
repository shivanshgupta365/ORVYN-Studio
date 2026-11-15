"""Experimental offline MuseTalk for a user-defined frontal human face crop.

This is not a face tracker. The caller must supply a tightly framed, stationary
human face image and audio they are authorized to animate. Core MuseTalk modules
remain pinned under runtime/MuseTalk with their MIT license.
"""
import json
import os
import sys
import time
from pathlib import Path
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'


def main():
    import cv2
    import numpy as np
    import torch
    from diffusers import UNet2DConditionModel
    from transformers import WhisperModel
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/'runtime/MuseTalk'))
    from musetalk.models.vae import VAE
    from musetalk.models.unet import PositionalEncoding
    from musetalk.utils.audio_processor import AudioProcessor
    req=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    models=Path(req['models']);out=Path(req['output']);out.mkdir(parents=True,exist_ok=True)
    started=time.time();device='cuda';dtype=torch.float16;torch.set_num_threads(4);torch.manual_seed(42)
    config=json.loads((models/'musetalk/musetalkV15/musetalk.json').read_text())
    config={k:v for k,v in config.items() if not k.startswith('_')}
    with torch.device('meta'):unet=UNet2DConditionModel(**config)
    state=torch.load(models/'musetalk/musetalkV15/unet.pth',map_location='cpu',mmap=True,weights_only=True)
    unet.load_state_dict(state,assign=True);del state
    unet=unet.to(device=device,dtype=dtype).eval()
    pe=PositionalEncoding().to(device=device,dtype=dtype)
    vae=VAE(model_path=str(models/'musetalk-vae'),use_float16=True)
    whisper=WhisperModel.from_pretrained(models/'musetalk-whisper',local_files_only=True,torch_dtype=dtype).to(device).eval()
    audio=AudioProcessor(str(models/'musetalk-whisper'))
    image=cv2.imread(req['image'])
    if image is None:raise ValueError('Face image is unreadable')
    h,w=image.shape[:2];x1,y1,x2,y2=req['crop']
    if not (0<=x1<x2<=1 and 0<=y1<y2<=1):raise ValueError('Invalid normalized face crop')
    x1,x2=round(x1*w),round(x2*w);y1,y2=round(y1*h),round(y2*h)
    if min(x2-x1,y2-y1)<64:raise ValueError('Face crop must be at least 64 pixels')
    crop=cv2.resize(image[y1:y2,x1:x2],(256,256),interpolation=cv2.INTER_LANCZOS4)
    with torch.inference_mode():
        features,samples=audio.get_audio_feature(req['audio'],weight_dtype=dtype)
        prompts=audio.get_whisper_chunk(features,device,dtype,whisper,samples,fps=24)
        del whisper,features
        latent=vae.get_latents_for_unet(crop)
        timestep=torch.tensor([0],device=device)
        variation=[];previous=None
        for index in range(0,len(prompts),4):
            batch=prompts[index:index+4].to(device=device,dtype=dtype)
            predicted=unet(latent.repeat(len(batch),1,1,1),timestep,encoder_hidden_states=pe(batch)).sample
            decoded=vae.decode_latents(predicted)
            for n,frame in enumerate(decoded):
                face=cv2.resize(frame,(x2-x1,y2-y1))
                # Feather the lower face to preserve eyes/hair and avoid a rectangular seam.
                mask=np.zeros(face.shape[:2],dtype=np.float32)
                cv2.ellipse(mask,(mask.shape[1]//2,int(mask.shape[0]*.78)),(int(mask.shape[1]*.40),int(mask.shape[0]*.20)),0,0,360,1,-1)
                mask=cv2.GaussianBlur(mask,(0,0),max(2,mask.shape[1]*.025))[...,None]
                composite=image.copy();composite[y1:y2,x1:x2]=(face*mask+image[y1:y2,x1:x2]*(1-mask)).astype(np.uint8)
                cv2.imwrite(str(out/f'{index+n:05d}.png'),composite)
                if previous is not None:variation.append(float(np.mean(np.abs(face.astype(float)-previous))))
                previous=face.astype(float)
    result={'engine':'MuseTalk 1.5','frames':len(prompts),'fps':24,'seconds':time.time()-started,
            'audio_seconds':samples/16000,'video_seconds':len(prompts)/24,'mean_frame_difference':float(np.mean(variation)),
            'peak_gpu_mb':torch.cuda.max_memory_allocated()/1024**2,'crop':req['crop'],
            'limitations':'Experimental stationary frontal human face only; synchronization and visual quality require review.'}
    (out/'metrics.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
