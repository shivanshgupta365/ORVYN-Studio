# ORVYN Studio architecture

ORVYN is a local Windows desktop application. Tauri owns a loopback-only Python service. React communicates with that service using a random per-launch capability. Model weights and all generated media stay on the machine. ChatGPT is an optional, explicitly authorized planning connection.

## Processes and storage

- `apps/desktop`: Tauri 2, React, TypeScript, Vite, Tailwind, Radix Dialog and Lucide. The compiled desktop starts its own backend and terminates only its own process tree on exit.
- `.venv`: FastAPI, Pydantic, SQLAlchemy, download tooling and the scheduler. It does not import PyTorch.
- `.venv-comfy`: CUDA PyTorch and pinned upstream ComfyUI. Only core nodes are enabled, with offline mode, partner nodes disabled, and offline Hugging Face loading. ComfyUI binds to 127.0.0.1:8188 and is stopped between incompatible stages.
- `.venv-audio`: CPU Kokoro and faster-whisper. Each task runs in a fresh process, releasing model memory on exit. All installed inference assets load offline.
- `.venv-qwen`: isolated Qwen3-TTS environment, CUDA BF16 and SDPA. Ryan, Serena, Aiden and Vivian are selectable; Ryan has passed actual inference.
- `data/orvyn.db`: SQLite WAL, persistent project specifications and job records.
- `data/projects/<project>/<scene>/<content hash>`: versioned keyframes, actual generated frames, narration, transcription and metrics.
- `data/projects/<project>/exports/<job>`: scene clips, captions, concat list, original synthesized chime, final MP4 and quality report.
- `models/cache`: configurable with ORVYN_MODELS. Immutable source revisions and checksums live in `models/manifest.json`.

## Render flow

The storyboard is validated before persistence. New scripts can be split into scenes offline using deterministic sentence drafting, explicitly distinguished from optional ChatGPT planning. A cross-process file lock plus a thread lock permits one inference job at a time. Scene assets are keyed by specification, style version, camera, aspect and voice. Existing completed assets are reused. Uploaded references are normalized to PNG and used directly as approved keyframes; this is not IP-Adapter identity conditioning. The 51 visual presets and 23 camera directions expand into complete prompts locally.

SDXL creates missing keyframes. The hybrid preset animates the second scene with the selected Wan or LTX engine and applies camera movement to other keyframes. Generative cinema animates every scene. Storyboard mode contains no diffusion-generated motion. Wan keeps the validated spatial resolution and permits one recovery attempt with fewer frames, then fails visibly. There is no silent engine substitution. Wan samples are saved as latent intermediates before tiled VAE decoding. Video frame and enhancement caches are separated by engine.

Kokoro or Qwen generates speech before timeline timing is finalized. Whisper Small transcribes the actual waveform on CPU. A basic script-word recall check flags major mismatches. Phrase timings from transcription create SRT captions. The scene duration expands when speech is longer than the requested minimum.

Optional ACE-Step generates a local instrumental score after visual and speech models are unloaded. Its graph uses the official 1.5 turbo split workflow with the 0.6B and 1.7B Qwen encoders. Optional Real-ESRGAN enhances frames in bounded tiles. FFmpeg scales and encodes scenes, ducks the music under narration, mixes an original synthesized chime, burns captions and exports H.264/AAC MP4. Source AI clips are short and slowed to the scene duration; neither longer native generation nor native export resolution is claimed. FFprobe checks dimensions, streams and duration; a full decode checks corruption. Visual review is still required. Adapter availability is separate from actual inference acceptance; consult the model inventory.

## Recovery and privacy

On service startup, database jobs whose owning process has exited become interrupted. Jobs owned by a live process are preserved. Resume starts a new job and reuses completed scene-stage assets. Cancellation interrupts ComfyUI or the owned audio/FFmpeg subprocess. Incomplete stages are rerun.

The backend requires a per-launch token. CORS allows only Tauri and the local development origin. File paths are constrained to the data directory. Imported images are decoded and re-encoded. No project content becomes an executable command. Dependencies and models are downloaded only during explicit installation operations.

ChatGPT authorization uses PKCE, state, nonce, signed ID-token validation and the official dynamic registration endpoint. A stable host ID is retained. Tokens are DPAPI-encrypted for the current Windows user and never returned to React. Planning requires a second explicit script-sharing consent, dynamically discovered models, and a completed Responses stream. No paid API-key fallback is enabled.

## Current boundaries

A per-user NSIS installer installs the desktop and locates the existing engine workspace through a resource configuration (or ORVYN_HOME). It does not bundle the large Python/model environment for a clean machine. Series memory, reusable character libraries, advanced timeline editing, language expansion and richer automated quality checks remain beyond the first-film milestone and must not be represented as finished.
