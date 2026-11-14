# Windows installation

The development checkout is `C:\Users\OMEN\Desktop\ORVYN`.

Requirements: Windows 11, NVIDIA driver supporting CUDA 12.8, Python 3.11, Git, Node.js, Visual Studio C++ build tools, Rust, and WebView2. Initial installation needs at least 100 GB free; optional expansion should retain 150 GB. Do not change paging settings automatically.

Run `scripts/diagnostics.ps1` for a machine-readable report. This machine has a tested CUDA tensor operation; consult `reports/cuda-test.json`. Tensor arithmetic is not a model inference test.

## Reproduce the environments

Use `scripts/install.ps1`. It creates isolated virtual environments, installs the recorded lockfiles, checks out the recorded ComfyUI revision, verifies FFmpeg and model hashes, and builds the desktop. It does not perform OAuth consent or publish anything. Inference tests are separate from installation.

Models install sequentially with Hugging Face Hub. On this network large streaming requests stalled, so `ORVYN_RANGE_DOWNLOAD=1` enables a bounded HTTP Range fallback. It keeps contiguous `.partial` files, validates every Content-Range, resumes from the last written byte, and checks the entire SHA256 before registration. Small files continue through Hugging Face Hub. Do not run multiple installers against the same model directory.

```powershell
Set-Location C:\Users\OMEN\Desktop\ORVYN
$env:ORVYN_RANGE_DOWNLOAD = '1'
$env:HF_HUB_DISABLE_XET = '1'
.\.venv\Scripts\python.exe scripts/download_models.py sdxl kokoro whisper qwen wan22
```

Optional engines are pinned in the same manifest. Run `scripts/install.ps1 -OptionalModels` during full setup, or use the Models page to install LTX-Video and ACE-Step individually. Their downloads share the same installation lock. LTX has custom open-weight license terms; review the saved license before redistribution or commercial deployment. Installation does not mark either engine inference-tested.

Never remove `.partial` files merely because a download is interrupted. Rerun the command. Gated models and license changes require review; the manifest generator refuses gated or license-unknown repositories.

## Launch

```powershell
Set-Location C:\Users\OMEN\Desktop\ORVYN
.\scripts\start.ps1
```

The desktop starts the backend automatically. The Windows installer is under `apps/desktop/src-tauri/target/release/bundle/nsis`. It installs the desktop for the current Windows user and reuses this verified engine workspace; it is not a self-contained model/runtime distribution. The installed app lives under `%LOCALAPPDATA%/ORVYN Studio`. Its `runtime-location.json` locates the engine workspace. Set `ORVYN_HOME` to override that location after moving the workspace. Keep the workspace and Python environments available. For a new computer, first reproduce the workspace environments with `install.ps1`; copying the small installer alone is insufficient.

Inference uses a cross-process lock. Do not start a second ComfyUI service on port 8188. ORVYN refuses to take over a service it did not start.

## Development

```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
Set-Location apps\desktop
npm.cmd ci
npm.cmd run tauri dev
```

Close the desktop before rebuilding its executable. Windows locks running executables.

ChatGPT sign-in opens the system browser. The user completes login and consent. Do not automate passwords, security dialogs or authorization approval. Offline/manual storyboarding remains available.
