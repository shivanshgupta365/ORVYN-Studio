# Development and acceptance runbook

1. Run diagnostics; retain available RAM/VRAM and disk measurements.
2. Verify model manifest revisions and licenses. Resume sequential downloads. Verify complete hashes.
3. Check CUDA tensor execution and headless ComfyUI connectivity separately from model inference.
4. Launch the compiled Windows application. Create/save the example project using its controls.
5. Generate through the desktop interface. Keep every keyframe, generated frame sequence, waveform, transcript and metrics file.
6. Inspect the preview. If an inference fails, preserve logs and use documented recovery settings; never mark camera animation as generative video success.
7. Export through the native save dialog. Validate dimensions, audio/video codecs, duration and full decoding with FFprobe/FFmpeg.
8. Test application restart and resume. Record human-facing GUI outcomes separately from programmatic tests.
9. Update `reports/acceptance.json` with actual results, including failed and untested requirements.

The test story is **The Dragon in My Apartment**, three scenes, fantasy anime, vertical 9:16, approximately 12–15 seconds. Use local SDXL, at least one real Wan clip, local TTS, real transcription timings and an original or licensed sound effect.

Useful evidence:

- `data/backend.log`: backend startup and errors (request access logging disabled).
- `data/comfy.log`: actual checkpoint loading, sampling and decoding logs.
- `data/projects/<id>/scene_*/<version>/*-metrics.json`: reproducible workflow and timing.
- `reports/tests-api.txt`: programmatic checks; resource-failure tests are injected conditions, not claims of observed OOM.
- `reports/npm-audit.json`: dependency audit snapshot.

The user must personally complete ChatGPT authentication and scope consent. Do not include tokens in logs or support artifacts. Capture only the status and result of an authorized planning request.
