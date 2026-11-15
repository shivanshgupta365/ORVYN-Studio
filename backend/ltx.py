"""Native-node adaptation of Lightricks' pinned 0.9.6 distilled workflow."""
import uuid
from pathlib import Path
import requests
from .core import DATA
from .styles import prompts

def video(comfy,scene,image,aspect,cancel,report,recovery=False,style='Fantasy anime',camera='auto',frames=97,prompt_override=None):
    comfy.video_mode=True;comfy.start()
    url='http://127.0.0.1:8188'
    with Path(image).open('rb') as f:
        r=requests.post(url+'/upload/image',files={'image':(uuid.uuid4().hex+'.png',f,'image/png')},timeout=30);r.raise_for_status();uploaded=r.json()
    w,h={'9:16':(512,896),'16:9':(896,512),'1:1':(640,640)}[aspect]
    length=33 if recovery else frames
    direction=prompts(scene,style,camera)
    if prompt_override is not None:
        direction['motion']=prompt_override
        direction['motion_source']='explicit reviewed shot direction'
    graph={
        '1':{'class_type':'CheckpointLoaderSimple','inputs':{'ckpt_name':'ltxv-2b-0.9.6-distilled-04-25.safetensors'}},
        '2':{'class_type':'CLIPLoader','inputs':{'clip_name':'t5xxl_fp8_e4m3fn_scaled.safetensors','type':'ltxv','device':'default'}},
        '3':{'class_type':'CLIPTextEncode','inputs':{'clip':['2',0],'text':direction['motion']}},
        '4':{'class_type':'CLIPTextEncode','inputs':{'clip':['2',0],'text':direction['negative']}},
        '5':{'class_type':'LoadImage','inputs':{'image':uploaded['name']}},
        '6':{'class_type':'LTXVPreprocess','inputs':{'image':['5',0],'img_compression':38}},
        '7':{'class_type':'LTXVImgToVideo','inputs':{'positive':['3',0],'negative':['4',0],'vae':['1',2],'image':['6',0],'width':w,'height':h,'length':length,'batch_size':1,'strength':1.0}},
        '8':{'class_type':'LTXVConditioning','inputs':{'positive':['7',0],'negative':['7',1],'frame_rate':24.0}},
        '9':{'class_type':'CFGGuider','inputs':{'model':['1',0],'positive':['8',0],'negative':['8',1],'cfg':1.0}},
        '10':{'class_type':'RandomNoise','inputs':{'noise_seed':scene['seed']}},
        '11':{'class_type':'KSamplerSelect','inputs':{'sampler_name':'euler_ancestral'}},
        '12':{'class_type':'ManualSigmas','inputs':{'sigmas':'1.0000, 0.9937, 0.9875, 0.9812, 0.9750, 0.9094, 0.7250, 0.4219, 0.0'}},
        '13':{'class_type':'SamplerCustomAdvanced','inputs':{'noise':['10',0],'guider':['9',0],'sampler':['11',0],'sigmas':['12',0],'latent_image':['7',2]}},
        '14':{'class_type':'VAEDecodeTiled','inputs':{'samples':['13',0],'vae':['1',2],'tile_size':512,'overlap':128,'temporal_size':32,'temporal_overlap':8}},
        '15':{'class_type':'SaveImage','inputs':{'images':['14',0],'filename_prefix':'orvyn/ltx-frames'}}}
    outputs,metrics=comfy.run(graph,cancel,report)
    metrics.update(art_direction=direction,source_width=w,source_height=h,source_frames=len(outputs['15']['images']),source_fps=24,recovery=recovery,workflow_source='Lightricks/ComfyUI-LTXVideo@864ffa6183ba39a9d799c465465d157f7cf93ba0')
    return [DATA/'comfy-output'/f['subfolder']/f['filename'] for f in outputs['15']['images']],metrics
