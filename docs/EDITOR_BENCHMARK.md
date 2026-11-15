# Local production editor benchmark

Reference reviewed: https://www.cardboard.ai/ on 15 November 2026. Only the public
website was inspected; no private Cardboard workspace or performance testing occurred.
Its prompt-to-first-cut workflow, conversational revisions, searchable footage and
editable timeline are useful product references. ORVYN is an independent implementation.

## Delivered in this iteration

- Build a rough cut from selected, analyzed local videos. The assistant selects and
  orders measured source ranges; a compiler validates IDs, bounds, duplicates and
  duration. Picture and original sound remain separate, aligned timeline clips.
- Picture and original sound are linked for timing, splits and removal. Picture sound
  controls address the audible dialogue copy; explicit unlinking remains available.
  Whole-edit AI instructions target each linked pair once. Silent exports are checked
  from decoded samples, including the normalization path.
- Preview before Apply. Application is one revision transaction, including attaching
  source assets. Undo restores the previous timeline and asset membership.
- Persistent edit conversation with provider, original request, explanation, revision
  and proposed/applied/discarded/stale status. Discard survives restarting the app.
  Applying a proposal and marking its status occur in one SQLite transaction.
- Search local filenames and transcripts, with exact source timestamps and playback.
- Separate Assistant, Transcript and Inspector tabs keep detailed controls out of the
  default editing flow. Word selections create measured ripple-cut proposals. Matching
  generated captions are rebuilt; customized overlapping captions require review first.
- Existing single-shot/whole-video editing and selected-scene editing remain available.
  Scene mode enforces a four-second minimum for picture clips from longer sources.
- Local inference remains the default. Optional ChatGPT and API-key providers use the
  same proposal schema, sharing preview and explicit consent. Their live account
  validation still requires the owner's credentials.

## Practical bounds

Rough-cut planning samples at most 24 measured ranges spread across up to 12 videos.
It uses measured dialogue and scene timings, not full-video visual understanding.
Filename-only ranges are labeled accordingly. Local visual analysis is a separate
selected-frame capability. The whole original remains available for manual editing.
This is a reviewed first-cut aid; it does not establish general storytelling accuracy.

The editor does not yet match a mature commercial platform in collaborative review,
effects breadth, automatic retake judgment, dense multicamera editing or unlimited
long-form semantic search. Those are not represented as completed capabilities.
The current local runtime targets this laptop; cloud collaboration is outside the
default private workflow.

## Evidence

`reports/rough-cut-acceptance.json` records real local Qwen inference, rendered preview,
source clip timing, atomic application and successful undo/redo. It explicitly
distinguishes the programmatic test from desktop acceptance.
`reports/word-edit-acceptance.json` records a real measured phrase-cut preview with
full decode validation and preservation of the original document.
`reports/rough-cut-desktop-acceptance.json` records the installed-interface workflow,
including source search, complete preview playback, Apply, Undo, Redo and native MP4
Save As. The saved export passed a complete decode check.
`reports/word-edit-desktop-acceptance.json` records selecting a measured word in the
installed Transcript tab, previewing the cut, applying it and undoing the transaction.
The updated installer also passed a two-launch single-instance check.
`tests/test_studio_assembly.py` exercises source-bound validation, aligned audio,
transaction recovery, search offsets, lifecycle conflicts and changed sharing hashes.
The existing 40-command benchmark covers a bounded editing command set, not arbitrary
requests or full Cardboard feature parity.
