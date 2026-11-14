# Troubleshooting

| Symptom | Evidence and recovery |
| --- | --- |
| Local engine fails to connect | Inspect `data/backend.log`. Check that Python 3.11 and `.venv` exist. Relaunch the desktop. |
| Download appears stuck | Inspect `reports/download.log` or `data/install-<model>.log`. Use the Range fallback and preserve partials. Do not start a second installer for the same files. |
| Missing model error | Open Models, install the required model and verify files. Resume the failed job after installation. Downloaded is not equivalent to inference-tested. |
| CUDA out of memory | Close GPU-heavy applications. Wan uses tiled VAE decoding and retries once with fewer frames while keeping the validated spatial resolution. Tiny 288×512 tests produced corrupt motion and are not used as a recovery profile. Inspect `data/comfy.log` and the scene failure file. |
| Decoding takes several minutes | Full Wan VAE decoding exhausted practical memory on this laptop. Use tiled decoding. Saved `.latent` intermediates under `data/comfy-output/orvyn` preserve the expensive sampled result for diagnosis. |
| Low RAM | Close games and other large applications. ORVYN preserves completed assets and fails below the resource guard. Windows paging configuration is a user decision. |
| Port 8188 in use | Close the other ComfyUI instance. ORVYN refuses to control an inference service it does not own. |
| Narration fails | Inspect the scene voice log. Confirm Kokoro files and the installed spaCy English data. Hindi/Hinglish are not enabled. |
| Speech mismatch | Inspect the transcript JSON and script-word recall. Correct narration or regenerate it; timestamps are from actual transcription. |
| FFmpeg fails | Inspect the export `ffmpeg.log`; verify the local FFmpeg directory and available disk space. |
| App was closed during rendering | Open Render Queue and Resume. Completed scene assets are reused; in-progress diffusion restarts. |
| ChatGPT unavailable | Continue with manual scenes. Sign-in and planning depend on account eligibility, granted scopes, model access and plan limits. No cloud video fallback runs. |
| Rust build says access denied | Close the running ORVYN executable, then rebuild. |

Logs and reports may contain local project text. Keep them local unless you explicitly choose to share them.
