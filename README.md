# ORVYN Studio

**Imagination, in motion.** A local Windows filmmaking application built with Tauri, React and Python. Write a storyboard, generate SDXL keyframes, animate with Wan 2.2 TI2V-5B, synthesize Kokoro or Qwen narration, transcribe with Whisper and export H.264/AAC MP4. Optional adapters support LTX-Video, ACE-Step instrumental music and Real-ESRGAN anime enhancement. See the inventory for each engine's actual test status.

This repository is an actively tested first milestone. Consult the reports for measured inference evidence; the full product specification is not all implemented.

**First film completed:** `exports/The Dragon in My Apartment.mp4` is a real 13.5-second local AI film exported through the installed desktop. See [release status and remaining work](docs/RELEASE_STATUS.md) and [acceptance evidence](reports/acceptance.json).

## Start

```powershell
Set-Location C:\Users\OMEN\Desktop\ORVYN
.\scripts\start.ps1
```

Open the dragon example or an existing project. Edit the visual prompt, movement and narration for each scene. **Save project** stores it locally. **Generate film** runs the sequential pipeline. A failed or interrupted job can **Resume** without discarding completed assets. Preview the result and use **Export MP4** for the native Windows save dialog.

The default hybrid mode contains one AI-animated scene and camera movement on the remaining keyframes. Choose **AI animation · every scene** for a fully generated sequence. Native AI clips are short and slowed to fit narration; their exact dimensions and frame counts appear in the editor. Storyboard camera moves are explicitly labelled and are not evidence of AI video inference.

The editor includes 51 visual looks and 23 camera directions with built-in detailed prompts. Uploaded references become a shot's starting frame. **New keyframe variation** changes only the selected scene's seed and preserves prior assets. Export captions separately as SRT after rendering.

Choose a film-wide video engine, or override it under a scene's **Advanced settings**. This allows a film to combine LTX's faster shots with Wan for more demanding motion. Speech, music and enhancement run sequentially to fit the GPU.

All media, model weights and backend processes stay local. **Continue with ChatGPT** is the only optional remote planning integration; sign-in and sending a script require user action. No cloud video service, paid API-key fallback or telemetry is enabled.

## Documentation and evidence

- [Installation](docs/INSTALL.md), [architecture](docs/ARCHITECTURE.md), [troubleshooting](docs/TROUBLESHOOTING.md)
- [Model manifest](models/manifest.json), [model license report](docs/MODELS.md)
- [Hardware detection](reports/hardware.json), [CUDA arithmetic check](reports/cuda-test.json)
- `reports/model-inventory.json`: reconciled installation and inference results
- `reports/*-benchmark.json`: measured model results, including failures, with exact revisions
- `data/projects/*/exports/*/quality.json`: export stream, dimensions, duration and decode checks
- `docs/PRODUCT_SPEC.txt`: full requested product specification

Run backend checks with `.venv/Scripts/python.exe -m pytest -q`. Build the frontend with `npm.cmd run build` inside `apps/desktop`. Build the desktop and per-user installer with `npm.cmd run tauri build`, after closing the running app.

## Limits

The personal Windows installer reuses this local engine workspace; it is not a standalone installer for a clean computer. Advanced series and character memory, IP-Adapter conditioning, advanced timeline manipulation, multi-character dialogue, Hindi/Hinglish speech and lip-sync remain unfinished. Offline storyboard drafting splits story sentences; it is not a local language model. ChatGPT login and real account eligibility require the user's own sign-in and have not been claimed tested without it.

Visual consistency and prompt fidelity require review. Wan has produced clean sampled frames at 704×1280 on this RTX 4060 Laptop GPU using tiled decoding. Tiny-resolution trials failed visual review and full VAE decoding exceeded practical memory; neither is used as the production fallback. Results and performance remain specific to the recorded settings.

Dependencies and model licenses retain their respective terms. Nothing is published or deployed by this repository’s setup scripts.
