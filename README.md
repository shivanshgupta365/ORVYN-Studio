# ORVYN Studio

**Imagination, in motion.** A local Windows AI film studio and AI video editor, built with Tauri, React, FastAPI, ComfyUI and FFmpeg.

- **Film Studio** creates storyboards, keyframes, animated shots, dialogue, music, captions and a finished video. Use **New film** to start and the film picker to return to a saved project.
- **AI Video Editor** imports existing footage, supports scene-by-scene or whole-video editing and previews validated AI edit proposals before applying them.

## Install and update

Extract the complete Windows offline kit and run **Install ORVYN.exe** from the extracted `ORVYN-Transfer` folder. Setup uses the included runtime and model files. A compatible NVIDIA GPU and driver are required for the tested animation workflow.

In **Settings**, choose **Check GitHub for updates**. The update source defaults to this repository. Each user who accesses the private release feed needs repository read access and a fine-grained token with **Contents: Read**. Save the token once in **GitHub update source**. For offline updates choose **Install update from file** and select the signed ZIP from the release.

## Development and models

- [Using ORVYN](docs/USING_ORVYN.md), [development installation](docs/INSTALL.md), [packaging and releases](docs/UPDATING_ORVYN.md)
- [Model download catalog](models/downloadable-models.json), [upstream licenses](models/licenses), [model redistribution terms](docs/THIRD_PARTY_MODELS.md)
- [Release checks](docs/RELEASE_ACCEPTANCE.md), [architecture](docs/ARCHITECTURE.md)

Run the backend tests with `.venv/Scripts/python.exe -m pytest -q`. To build the Windows app and its per-user setup executable, run `npm.cmd run tauri build` from `apps/desktop`.

Automatic generation requires take review for continuity and stable character design. The OMEN has been validated for local use. Another computer needs its own hardware check. ChatGPT sign-in and optional OpenAI API access use the recipient's own credentials.
