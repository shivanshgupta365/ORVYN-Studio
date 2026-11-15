"""Offline SDXL + IP-Adapter inference in an isolated CUDA worker."""
import json
import os
import sys
import time
from pathlib import Path
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'


def main():
    import torch
    from PIL import Image
    from diffusers import StableDiffusionXLPipeline
    from transformers import CLIPVisionModelWithProjection
    req=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    root=Path(req['models']);started=time.time()
    encoder=CLIPVisionModelWithProjection.from_pretrained(root/'ip-adapter/models/image_encoder',torch_dtype=torch.float16,local_files_only=True)
    pipe=StableDiffusionXLPipeline.from_single_file(root/'sdxl/sd_xl_base_1.0.safetensors',
        config=str(root/'sdxl-config'),torch_dtype=torch.float16,local_files_only=True,
        image_encoder=encoder,add_watermarker=False)
    pipe.load_ip_adapter(str(root/'ip-adapter'),subfolder='sdxl_models',weight_name='ip-adapter_sdxl_vit-h.safetensors',image_encoder_folder=None,local_files_only=True)
    pipe.set_ip_adapter_scale(req.get('strength',.65))
    pipe.enable_model_cpu_offload();pipe.enable_vae_tiling()
    image=Image.open(req['reference']).convert('RGB')
    # Encode every 75-token chunk with both SDXL text encoders. Diffusers' default
    # 77-token truncation silently discarded most of our detailed production packs.
    texts=[req['prompt'],req['negative']]
    token_sets=[[tokenizer(text,add_special_tokens=False).input_ids for text in texts]
                for tokenizer in (pipe.tokenizer,pipe.tokenizer_2)]
    chunks=max(1,max((len(tokens)+74)//75 for group in token_sets for tokens in group))
    embeddings=[];pools=[]
    with torch.inference_mode():
        for text_index in range(2):
            encoded=[];pooled=[]
            for tokenizer,encoder,group in zip((pipe.tokenizer,pipe.tokenizer_2),(pipe.text_encoder,pipe.text_encoder_2),token_sets):
                hidden=[];projection=[]
                for index in range(chunks):
                    tokens=[tokenizer.bos_token_id]+group[text_index][index*75:(index+1)*75]+[tokenizer.eos_token_id]
                    tokens += [tokenizer.pad_token_id]*(77-len(tokens))
                    result=encoder(torch.tensor([tokens],device=pipe._execution_device),output_hidden_states=True)
                    hidden.append(result.hidden_states[-2])
                    if getattr(result,'text_embeds',None) is not None:projection.append(result.text_embeds)
                encoded.append(torch.cat(hidden,dim=1))
                if projection:pooled=torch.stack(projection).mean(dim=0)
            embeddings.append(torch.cat(encoded,dim=-1));pools.append(pooled)
    output=pipe(prompt_embeds=embeddings[0],negative_prompt_embeds=embeddings[1],pooled_prompt_embeds=pools[0],negative_pooled_prompt_embeds=pools[1],ip_adapter_image=image,
        width=req['width'],height=req['height'],num_inference_steps=24,guidance_scale=6.5,
        generator=torch.Generator('cpu').manual_seed(req['seed'])).images[0]
    output.save(req['output'])
    metrics={'engine':'sdxl-ip-adapter','seconds':time.time()-started,'seed':req['seed'],
             'reference':req['reference'],'strength':req.get('strength',.65),
             'width':req['width'],'height':req['height'],'prompt_chunks':chunks,'peak_gpu_allocated_mb':torch.cuda.max_memory_allocated()/1024**2}
    Path(req['output']+'.json').write_text(json.dumps(metrics,indent=2))


if __name__=='__main__':main()
