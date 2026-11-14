"""Resolve official repository files and immutable revisions before downloading."""
import json
from pathlib import Path
from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]
SPECS = {
    'sdxl': ('stabilityai/stable-diffusion-xl-base-1.0', ['sd_xl_base_1.0.safetensors'], 'image'),
    'wan22': ('Comfy-Org/Wan_2.2_ComfyUI_Repackaged', ['split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors', 'split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors', 'split_files/vae/wan2.2_vae.safetensors'], 'video'),
    'kokoro': ('hexgrad/Kokoro-82M', ['config.json','kokoro-v1_0.pth','voices/af_heart.pt'], 'speech'),
    'whisper': ('Systran/faster-whisper-small', ['config.json','model.bin','tokenizer.json','vocabulary.txt'], 'transcription'),
    'qwen': ('Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice', None, 'speech'),
}

def main():
    api = HfApi()
    manifest = {'version': 1, 'models': []}
    for key, (repo, names, task) in SPECS.items():
        info = api.model_info(repo, files_metadata=True)
        files = {f.rfilename: f for f in info.siblings}
        selected = names or [n for n in files if n.endswith(('.json','.safetensors','.txt','.model')) and not n.startswith('.')]
        entry = dict(id=key, repo=info.id, revision=info.sha, license=info.card_data.get('license') if info.card_data else None, gated=info.gated, task=task, status='unverified_on_hardware', files=[])
        if not entry['license'] or info.gated:
            raise RuntimeError(f'{repo}: license/access requires review')
        for name in selected:
            f = files[name]
            entry['files'].append(dict(name=name, size=f.size, sha256=f.lfs.sha256 if f.lfs else None, git_blob=f.blob_id, url=f'https://huggingface.co/{info.id}/resolve/{info.sha}/{name}'))
        entry['size'] = sum(f['size'] for f in entry['files'])
        manifest['models'].append(entry)
        print(key, info.sha, entry['license'], round(entry['size']/1e9,3), 'GB', flush=True)
    (ROOT/'models/manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

if __name__ == '__main__': main()
