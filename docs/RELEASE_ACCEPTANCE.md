# ORVYN OMEN release checks

The local build includes Film Studio, AI Video Editor and an offline Windows kit.
Keep the installer and its adjacent `engine` directory together. The packaged
model files matched the 71 size and SHA-256 entries in the catalog. The embedded
WebView2 installer has a valid Microsoft signature.

| Check | Result | Evidence |
| --- | --- | --- |
| Updated Windows installer | The installer upgraded the OMEN with exit code 0. ORVYN relaunched with its local engine connected. The saved dragon project retained the same database content. | `film-project-switch-release.json` |
| Film Studio project controls | New film opened a blank storyboard from a saved film. The Film project picker restored the nine-scene project and playable preview. Both controls warned about an unsaved draft. Keep editing retained it, and discarding the test draft left the saved film intact. The independent editor also opened after the upgrade. | `film-project-switch-release.json` |
| Film Studio | The 45-second dragon film assembled in the desktop app, played through and saved via Windows Save As. Every shot uses native 24 fps local video generation. The exported canvas is 720×1280. | `b01a2e2c615f4bb28b1c644d938a15e1-delivery-integrity.json` |
| Film quality | The climb briefly crops the dragon and the yawn changes its proportions. Two alternate closing trials failed action or identity review. The retained version stays a review demo. | `continuous-descent-final-review.json`, `closing-take-final-trials.json` |
| Fresh film from a prompt | A new 15-second film generated in 318 seconds in a separate empty workspace. Character design varied across cuts. | `new-prompt-to-video-acceptance.json` |
| Individual shot retakes | A real LTX motion seed variation retained the keyframe and full export. The installed app's Generate shot motion and Watch take controls generated and played a 120-frame preview. | `isolated-shot-motion-acceptance.json`, `final-desktop-handoff.json` |
| Repeat assembly | Three assemblies produced identical MP4 bytes. The two repeats reused cached local sources. | `consecutive-film-render-verification.json` |
| Independent editing | Real Windows footage import, timeline operations, local proposal preview and Apply, playback and export. The 55-second walkthrough shows editing during a Wan film render. | `editor-walkthrough-delivery.json`, `linked-audio-desktop-acceptance.json` |
| Local AI commands | 40 of 40 supported single-intent prompts produced correct, schema-valid results on the benchmark. | `editor-command-benchmark.json` |
| Portable film and scene editing | The desktop opened the film in the editor and saved the portable ZIP. A restored project had nine picture clips, nine narration clips, one score and nine captions. Export had 1,080 frames and 2,160,000 audio samples. A real local proposal changed the selected shot only, then Undo restored the timeline. | `final-desktop-handoff.json`, `film-portable-restore-export.json`, `portable-film-editor-assistant.json` |
| ProRes | Desktop Save As produced the 325-frame master with 650,000 audio samples from zero. The H.264 viewing copy played to completion. | `exact-audio-desktop-acceptance.json` |
| Mixed workspace stability | The build used for the film and master ran unchanged for 60 minutes and 5 seconds. All 346 health samples passed. The median local health request took 14.6 ms and peak sampled VRAM use was 7,111 MiB. | `mixed-workspace-soak-summary.json` |
| Automated code and media regression | All 110 tests passed. | `shot-motion-release.json` |
| Fresh offline package | Setup completed in a separate location while the installed app stayed open. All four bundled Python environments loaded with only System32 on PATH. The fresh runtime imported and exported media. | `fresh-release-runtime-2026-11-16.json` |
| Fresh local generation and editor | The fresh runtime generated and decoded a new five-second 120-frame H.264/AAC animation from a supplied reference. It also restored the portable film, used local AI to edit one scene, previewed and exported all 1,080 frames, restored the previous timeline and rejected the stale proposal. | `fresh-release-inference-2026-11-16.json`, `fresh-release-editor-2026-11-16.json` |
| Optional cloud accounts | Provider selection, consent and request handling have code tests. Live ChatGPT sign-in and API-key requests require the owner's credentials. | `tests/test_studio_providers.py` |
| Another PC | The package restored and rendered a film in a fresh local workspace without developer tools on PATH. The second laptop still needs a hardware and installation check. | `film-portable-restore-export.json` |

The model artifacts, test receipts and downloadable source catalog are in
`reports` and `models` at the project root. The guide in
`engine/docs/USING_ORVYN.md` travels with the Windows kit.
