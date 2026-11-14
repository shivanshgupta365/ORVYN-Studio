# ORVYN Studio 0.1 — first-film milestone

Recorded on 15 November 2026. The installed Windows app now creates, renders, previews and exports a real local AI film. **The full product specification is not finished.** This is the working first-film milestone prioritized in section 30.

## Finished and tested

- Installed Tauri/React desktop with local Python backend, SQLite project persistence, editorial identity, 51 detailed visual presets and 23 camera directions.
- All eight requested engines downloaded from recorded sources, integrity-verified and tested with actual inference: SDXL, Wan, Kokoro, Qwen3-TTS, Whisper, LTX, ACE-Step and Real-ESRGAN.
- Sequential CUDA/CPU execution, memory and disk guards, resumable model installation, persistent render stages, native cancellation and restart/resume tests.
- Reference-image upload, per-scene prompts, seed and engine overrides, generated speech and transcription, original generated music, anime enhancement, MP4 preview and native MP4/SRT export.
- 32 automated checks passed. Frontend, Rust release and NSIS installer builds passed. The installed application was used for the final acceptance actions.

The local demo is `exports/The Dragon in My Apartment.mp4`: **13.5417 seconds, 720×1280, H.264/AAC**, three animated scenes, three caption segments. Its SHA256 is `83aae7743f249951ee6ff5a98fdc474fcd5b06f022d6d6b1f27bd652c4be3b37`. The exported file is byte-identical to the rendered MP4 and fully decodes without errors. Whisper recovered every narration word from the final music-and-speech mix. Peak audio level is −3.7 dBFS; no clipping was detected by that measurement.

The first two shots use LTX; the final shot uses Wan. The final Wan take was generated and reviewed in an isolated diagnostic project, then reused byte-for-byte in the desktop project. This is recorded in `reports/demo-take-provenance.json`. The final **Generate film**, preview playback through the end, and both Save As exports were performed in the installed ORVYN interface. No simulated AI motion or cloud media generation is used in this film.

## Measured performance

These are individual local runs, not universal speed guarantees. Memory is sampled; GPU-used measurements and PyTorch allocation measurements are different quantities. Full startup, audio and export time can exceed the inference-stage times below.

| Engine/run | Measured stage time | Sampled system RAM | GPU measurement |
| --- | ---: | ---: | ---: |
| SDXL keyframe | 15.49 s | 11.77 GiB | 6,887 MiB used |
| Wan final shot, 73 frames, 704×1280 | 760.10 s | 14.56 GiB | 7,143 MiB used |
| LTX trial, 97 frames, 512×896 | 31.07 s | 12.08 GiB | 7,047 MiB used |
| Kokoro 2.525 s narration, including load | 28.08 s | 10.72 GiB | CPU |
| Qwen Ryan, 3.2 s narration | 15.76 s | 11.15 GiB | 2,132 MiB allocated by PyTorch |
| Whisper on the exported film | 3.97 s | 9.28 GiB | CPU |
| ACE-Step 15 s instrumental bed | 12.42 s | 11.39 GiB | 5,517 MiB used |
| Real-ESRGAN batch, 73 Wan frames | 20.94 s | Not separately sampled | Vulkan execution |

The laptop has an RTX 4060 Laptop GPU with 8,188 MiB VRAM and 15.71 GiB usable RAM. Final idle snapshot: 7.05 GiB RAM available and 214.75 GiB free disk. The narrow RAM headroom during Wan explains why larger models and full VAE decoding were unsuitable. Hardware expansion should prioritize system-memory headroom before larger clips; a higher-VRAM GPU would be needed for substantially larger model workloads. No hardware purchase or system paging change was made.

## Implemented but not fully verified

- Optional ChatGPT authorization and planning adapter. The user's own login, consent, Plus/Pro eligibility and actual account limits remain untested. Local rendering works without signing in.
- Qwen's additional selectable English speakers. Ryan is the voice tested with inference and exact-sentence transcription.
- Physical GPU out-of-memory recovery. The retry/failure behavior passed an injected CUDA OOM test; physical VRAM exhaustion was not used as that test.
- Initial setup is scripted with pinned dependencies, but installation on a separate clean Windows machine has not been exercised.

## Experimental and quality limits

- Video models can miss actions or alter details. Rejected low-resolution Wan outputs and unsuccessful LTX fire effects are retained as failed experiments, not counted as successful visual results.
- The accepted demo retains minor line/scale drift. Hatching is conveyed by a cut. The final flame persists until the cut, rather than completing the requested sneeze-and-disappear action.
- Native clips are short: LTX provides 97 frames and Wan 73 at nominal 24 fps in this film. They are slowed to 4.5-second scenes and enhanced/scaled to the export canvas. The output is not native 720p generation throughout.
- Greedy Qwen decoding was stopped after an abnormally long short-sentence trial. Seeded sampling produced the exact sentence without the earlier leading filler. This is a single-sentence verification, not a guarantee for arbitrary long scripts.
- The editorial wordmark and restrained icon are implemented; the user has not yet reviewed this version as a final accepted identity.

## Not implemented

Advanced series and character memory, IP-Adapter identity conditioning, advanced timeline manipulation, multi-character dialogue, lip-sync, Hindi/Hinglish speech and a standalone engine/runtime installer remain unfinished. Offline story drafting is deterministic sentence splitting, not a local language model.

The current **personal NSIS installer** installs the desktop and connects to this verified workspace. It does not bundle the Python environments or roughly 50 GB of model weights. Keep `C:\Users\OMEN\Desktop\ORVYN` in place. The installed app is `%LOCALAPPDATA%\ORVYN Studio\orvyn-studio.exe`, with a Start-menu shortcut.

## Handoff and next priorities

Launch from the Start menu or run `scripts/start.ps1`. Open **The Dragon in My Apartment** to inspect the working project. Installation and clean-workspace reproduction are documented in `INSTALL.md`; runtime separation and privacy in `ARCHITECTURE.md`; recovery in `TROUBLESHOOTING.md`.

Exact dependency versions are in the four `requirements*.lock` files, `apps/desktop/package-lock.json` and `apps/desktop/src-tauri/Cargo.lock`. CUDA PyTorch includes its required CUDA runtime; no separate system CUDA toolkit was needed for inference. Model URLs, filenames, sizes, revisions, licenses and published/calculated checksums are in the manifests and `MODELS.md`.

The next engineering priorities are a clean-machine installer/bootstrap test, character continuity and a reusable reference library, stronger scene-level quality checks, timeline editing, and language/voice expansion. Optional ChatGPT planning can only be accepted after the user's own successful login and consent.

Evidence: `reports/acceptance.json`, `reports/model-inventory.json`, per-model benchmark reports, `reports/installer.json`, `reports/tests-api.txt`, `reports/restart-recovery.json`, `reports/gui-cancellation.json`, `reports/gui-final-film.jpg`, and `reports/gui-models-final.jpg`.
