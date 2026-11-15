# ORVYN personal production studio — implementation and evidence

Updated 15 November 2026. ORVYN runs on the tested OMEN. Film Studio and AI Video
Editor have separate workspaces and share the local media library and render queue.

## Editing modes

Choose **Whole video · one request** for instructions affecting the entire edit.
Choose **Scene by scene · minimum 4s** to target one selected picture clip.
Scene divisions follow detected shot changes or fixed four-second sections.
Short tails merge into the preceding scene; originals under four seconds remain intact.
Switching back to Whole video preserves cuts. Undo restores the division as one operation.
Scene mode rejects other-shot edits, global canvas changes and video trims below the minimum.
Titles and captions can be shorter than four seconds.

Local proposals are validated before preview and application. Review the rendered proposal;
Apply commits one undoable revision. Stale proposals fail. The first natural-language
monochrome scene request was safely rejected; focused scene instructions then passed actual
local inference for monochrome, fades and scene-relative titles.

## Implemented studio

Film Studio produces storyboards, local keyframes, motion, narration, music and captions.
Open in Video Editor transfers finished films as editable picture, dialogue, music and
caption tracks. Independent footage imports through native dialogs with managed originals,
proxies, relinking, waveform/transcript analysis and recoverable project history.

Editing includes trim/split/move, ripple removal, speed, framing, transform keyframes,
colour, text/shapes, fades, captions, measured silence removal, music ducking, steady-noise
reduction and loudness normalization. Transitions use fades and overlaps; there is no large
effects marketplace. Rough-cut playback supports interaction. Render Preview for exact
colour, audio processing and the same compiler used by export. Highlight assembly uses
requested ranges and available analysis; editorial judgment still requires review.

Character/world libraries retain references, appearance, voices and continuity notes.
IP-Adapter conditioning, take comparison/selection/locking, frozen snapshots and separate
image/video/speech cache keys preserve approved work. Production packs cover cinematic,
documentary, anime, vintage, commercial, music video and graphics directions.

## Installed local runtime

The installed application is under %LOCALAPPDATA%\ORVYN Studio with its managed engine,
four Python environments, models and data in the adjacent engine directory. It no longer
requires this development checkout. Legacy data was backed up and copied, preserving the
source workspace, original media and exports.

Keep the complete exports/ORVYN-Transfer folder together and run Install ORVYN.exe.
The installer configures bundled Python and dependencies without Node, Rust, Git, system
Python or internet downloads. The signed Microsoft WebView2 standalone installer is embedded
for systems missing the runtime. Model payload is about 59 GB, plus runtime and working media.
Same-volume hardlinks reduce duplicate immutable storage; another disk needs real free space.
The reusable kit excludes private projects and credentials. Portable project exports include
media, revision history and provenance. Authenticate separately on a second laptop.

models/downloadable-models.json records exact sources, revisions, filenames, byte counts,
SHA256 values and license documents. Official working defaults were retained; no unverified
checkpoint replaced them based on an “uncensored” label. Downloads and repairs are resumable.

Local processing is the default. The managed Qwen3-VL assistant loads its vision projector
only for visual analysis. ChatGPT sign-in and API keys are separate optional providers, with
content previews and explicit text/media consent. Credentials use Windows DPAPI; bundles
exclude them. There is no silent cloud fallback.

## New animation policy

The previous 45-second film was rejected for action and continuity quality. It is a
draft, not the final accepted demonstration. Technical decode and model-loading tests
did not establish a coherent animated film.

New projects generate every animation shot at native 24 fps for its requested duration.
Short generated clips are not silently stretched. Storyboard previews are separate
from animation. Connected shots use the preceding generated take's last frame;
deliberate cuts remain available. Pixel-change checks flag near-static output but
never approve storytelling, identity or motion. New exports remain labeled drafts.

**A Window of His Own** is the current 45-second demo. Nine five-second shots use
local Wan 2.2 or LTX frames, local Kokoro narration, an ACE-Step score, and Whisper
captions. Seven shot joins use a hash-matched final source frame from the previous
take. The scene at 20 seconds cuts back to the original front view. The 720×1280
MP4 has 1,080 frames at 24 fps and played through in the desktop app. Frame
sampling still shows drifting proportions in the climb and yawn. The film stays
in review pending resolution of those visual issues.

The updated desktop saved `exports/A Window of His Own - Desktop Export.mp4`
through its Windows Save As dialog. Its bytes match the generated render.
Opening the film in AI Video Editor produced nine picture clips, nine dialogue
clips, one score and nine editable captions. The app saved a portable ZIP with
ten verified media files. An equivalent bundle restored in a fresh offline
workspace produced 1,080 video frames and 2,160,000 audio samples at 48 kHz.
See `reports/final-desktop-handoff.json` and `reports/film-portable-restore-export.json`.

## Verification

- 110 backend and media tests cover rational timing, real FFmpeg VFR/rotation/Unicode/no-audio
  cases, preview/export frame counts, history, stale proposals, provider failures, corrupt
  bundles, download resume/repair, disk-space guards, cancellation and interrupted work.
- The latest source candidate also fixes linked picture/original-sound controls, whole-edit
  paired operations, silent-mix normalization, engine-specific take identity and connected
  storyboard planning before video generation. Those changes were installed. The next
  desktop playback test exposed delayed AAC audio with invalid padding timestamps.
  The source correction now passes decoded silence/onset checks for preview and export,
  including the actual imported project. Limiter makeup gain is disabled to retain
  headroom. These changes are installed: the muted first interval decoded to silence,
  subsequent speech played at its correct timing, and the unmuted native MP4 export
  played through its last frame while Wan rendered. See linked-audio-desktop-acceptance.json.
  Native ProRes and WAV stems also rendered; desktop testing exposed unsupported ProRes
  playback in WebView2. A derived H.264 viewing copy now plays through the end in the
  installed editor. The master remains ProRes. A subsequent precision check found the
  normalized master audio 63 milliseconds short. The installed correction now produces
  exactly 650,000 samples from zero for this 325-frame project. The actual desktop export,
  viewing-copy playback and native save passed; see exact-audio-desktop-acceptance.json.
- Installed desktop handoff: a nine-revision project exported and reopened with equivalent
  timing and verified media, historical split restoration and Undo passed, and a 325-frame
  MP4 exported while Wan inference continued. See portable-project-desktop-acceptance.json.
- Actual Qwen assistant: 40/40 supported single-intent requests valid and correct.
  Compound and sampled-frame analysis have separate evidence. This is a bounded command
  benchmark, not a guarantee for arbitrary instructions.
- Installed desktop: native import, proposal preview/apply, undo/redo, live playback,
  scene editing, native MP4 and project ZIP export. Fresh installed SDXL/LTX inference
  ran while an independent imported-footage edit remained usable.
- Three consecutive assemblies of the current 45-second film produced identical
  MP4 bytes. The first ran in Film Studio with four fresh motion takes and a fresh
  score. The two terminal replays used the installed pipeline and cached media.
  Source frames ran at 24 fps. Wan's native size was 704×1280 and LTX's was 512×896.
  The exported canvas is 720×1280.
- A fresh 15-second project ran the local planner, SDXL, LTX, Kokoro and Whisper
  in 318 seconds using an empty data directory. The robot changes design across
  independent cuts and one shot has weak motion. This run verifies generation and
  export. It still needs continuity direction and take review. See
  new-prompt-to-video-acceptance.json and new-prompt-animation-samples.jpg.
- The updated installer includes per-shot motion generation and take playback.
  A real LTX variation produced a 120-frame preview in the packaged runtime.
  It retained the exact starting image and the existing assembled film. See
  isolated-shot-motion-acceptance.json and shot-motion-release.json.
- A one-hour observer completed 350 samples without sampling errors. It included one
  deliberate app update/restart. Low RAM exposed pinned-offload pressure; pinned and async
  offloading were disabled for this laptop. A subsequent actual LTX pass took 27.98s,
  peaked at 10.4 GB system RAM and 6,951 MiB GPU use. A later uninterrupted one-hour
  run passed all 346 samples on the build used for the demo and exact master export.
  The installed follow-up passed separate launch, native export, editor handoff
  and shot playback checks. See mixed-workspace-soak-summary.json.
- Fresh installed-location checks passed with developer tools removed from PATH, including
  actual media import/export. Optional Qwen SoX/flash-attention import warnings remain;
  the tested synthesis path uses standard PyTorch.
- Source and installed runtime receipts, rejected attempts and benchmark details remain
  under reports. Final production acceptance is still outstanding.

## Explicit limits

MuseTalk loaded and generated duration-aligned frames within memory. Mouth quality
failed visual review, so the feature remains disabled. Hindi/Hinglish and multiple
voices have actual inference evidence. Pronunciation and names still need listening review.

ChatGPT account eligibility, login and live API-key validation require the owner's
credentials and remain unverified. The brother's laptop still needs compatibility
testing. The local inference checks observed loopback communication for the model
worker. The Windows WebView2 runtime made separate external connections in socket
samples. The samples identify the process and endpoint only. See Microsoft's
[WebView2 data and privacy documentation](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/data-privacy).
