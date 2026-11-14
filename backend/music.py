"""Local ACE-Step 1.5 music, based on the official split-file workflow."""
from .core import DATA

def generate(comfy,seconds,cancel,report,seed=42,style='Fantasy anime'):
    tags=('Instrumental cinematic underscore, gentle piano and delicate celesta, soft warm strings, '
          'magical discovery, playful wonder, intimate small ensemble, slow evolving melody, '
          'restrained percussion, warm clear production, no vocals, no singing, no speech. '
          f'Visual mood: {style}. Leave space for spoken narration.')
    duration=max(15.0,seconds)
    graph={
        '1':{'class_type':'UNETLoader','inputs':{'unet_name':'acestep_v1.5_turbo.safetensors','weight_dtype':'default'}},
        '2':{'class_type':'DualCLIPLoader','inputs':{'clip_name1':'qwen_0.6b_ace15.safetensors','clip_name2':'qwen_1.7b_ace15.safetensors','type':'ace','device':'default'}},
        '3':{'class_type':'VAELoader','inputs':{'vae_name':'ace_1.5_vae.safetensors'}},
        '4':{'class_type':'TextEncodeAceStepAudio1.5','inputs':{'clip':['2',0],'tags':tags,'lyrics':'[Instrumental]','seed':seed,'bpm':90,'duration':duration,'timesignature':'4','language':'en','keyscale':'C major','generate_audio_codes':True,'cfg_scale':2.0,'temperature':0.85,'top_p':0.9,'top_k':0,'min_p':0.0}},
        '5':{'class_type':'ConditioningZeroOut','inputs':{'conditioning':['4',0]}},
        '6':{'class_type':'EmptyAceStep1.5LatentAudio','inputs':{'seconds':duration,'batch_size':1}},
        '7':{'class_type':'ModelSamplingAuraFlow','inputs':{'model':['1',0],'shift':3.0}},
        '8':{'class_type':'KSampler','inputs':{'model':['7',0],'positive':['4',0],'negative':['5',0],'latent_image':['6',0],'seed':seed,'steps':8,'cfg':1.0,'sampler_name':'euler','scheduler':'simple','denoise':1.0}},
        '9':{'class_type':'VAEDecodeAudio','inputs':{'samples':['8',0],'vae':['3',0]}},
        '10':{'class_type':'SaveAudio','inputs':{'audio':['9',0],'filename_prefix':'orvyn/music'}}}
    outputs,metrics=comfy.run(graph,cancel,report)
    file=outputs['10']['audio'][0]
    metrics.update(requested_seconds=duration,tags=tags,workflow_source='Comfy-Org/workflow_templates@ea7faae6999fb31338f43408ff4a575bd3f7d9a0')
    return DATA/'comfy-output'/file['subfolder']/file['filename'],metrics
