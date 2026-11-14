# Optional engine review

Reviewed against official sources on 2026-11-15. Consult `reports/model-inventory.json` for the current installation and inference results; an adapter or downloaded checkpoint alone is not acceptance evidence.

- **Real-ESRGAN:** official NCNN Windows v0.2.5.0 release, BSD-3-Clause. Archive CRC and recorded SHA256 verified; real anime x2 inference passed. Integrated as an optional tiled enhancement. The publisher supplied no SHA256, so the manifest distinguishes the calculated archive digest.
- **LTX-Video 2B distilled:** the pinned 0.9.6 distilled checkpoint and its scaled FP8 T5 dependency total 11.50 GB. Both are downloaded and hash-verified. Real 33-frame benchmarking and 97-frame project shots passed at 512×896. The adapter follows Lightricks' pinned low-level distilled workflow using native ComfyUI nodes. Two dragon motion shots passed visual review; attempted fire effects did not, so the demo uses Wan for its last shot. LTXV Open Weights 0.X terms apply, with use restrictions and a separate commercial license for entities at the stated revenue threshold; T5 is Apache-2.0.
- **ACE-Step 1.5:** the official Comfy-Org turbo split workflow uses the 2B diffusion model, 0.6B and 1.7B Qwen encoders and audio VAE, totaling 10.03 GB. Real 15-second stereo 48 kHz music inference and full audio decoding passed. It runs sequentially after video and speech unload. The larger XL/4B variants were not selected. Original project metadata and source declare MIT; the Comfy repack declares Apache-2.0. Exact files and revision are in the manifest; the original source license and provenance are saved locally.
- **Community checkpoints advertised as uncensored:** no unverified candidate adopted. Original local Wan weights remain the baseline; an advertising label does not establish compatibility, provenance or rights.

Official sources:

- https://github.com/xinntao/Real-ESRGAN
- https://huggingface.co/Lightricks/LTX-Video
- https://huggingface.co/Lightricks/LTX-Video/blob/8984fa25007f376c1a299016d0957a37a2f797bb/LTX-Video-Open-Weights-License-0.X.txt
- https://huggingface.co/Comfy-Org/ACE-Step-1.5
- https://huggingface.co/ACE-Step/Ace-Step1.5
- https://github.com/ace-step/ACE-Step-1.5
