# Using ORVYN

ORVYN has two workspaces. Film Studio creates new media. AI Video Editor works with
your own footage or a film opened from Film Studio. Both use the same local library
and queue. Local assistance is the default.

## Make a film

1. In **Film Studio**, click **New film**, write the story and choose a visual
   style. Use the **Film project** picker to reopen a saved film. ORVYN asks
   whether to save changes before switching away from an edited film. Styles
   provide lighting, framing and movement defaults.
2. Draft and review the shots before generating. Give each shot one clear action.
   Use four to ten seconds for native animation; split longer actions into shots.
3. Add character references and choose voices. Connected shots use the previous
   generated frame. Use a deliberate cut when changing location or viewpoint.
4. Generate the film. Completed stages remain available if a later stage fails.
   Changing narration or captions can reuse unchanged generated footage.
5. Use Larger preview and Review animated shots. Check the actual action, character,
   setting, timing and sound. A successful render is still a draft until reviewed.
   Use Generate shot motion or New motion take to work on just the selected shot.
   Open Saved takes and choose Watch take to preview it. Keep alternatives and
   lock an approved take. Generate film assembles the selected footage and sound.
6. Export MP4, or choose Open in Video Editor to finish the individual shots,
   dialogue, score and captions on a timeline.

Native generation size and export size are different. Scaling a shot for a larger
export does not create new native detail. Storyboard camera animation is identified
separately from generated video.

## Edit existing footage

1. Open AI Video Editor, create an edit and import media. Originals are copied into
   the managed library; lightweight playback copies keep editing responsive.
2. Add media to the timeline. Picture and original sound are linked. Trim, split,
   move or ripple-delete them together; unlink when separate timing is intentional.
3. Choose whole-video editing for one instruction, or scene editing for focused
   changes. Scene divisions have a four-second minimum.
4. Use Assistant for an edit request, Transcript for a phrase cut, or Inspector for
   manual framing, speed, volume, colour and fades. A proposal does not modify the
   project until you preview it and choose Apply. Apply is one undoable operation.
5. Use the live rough cut to navigate. Render Preview timeline to check the final
   colour, effects and audio mix. Saved revisions and project history support recovery.
6. Choose MP4 for ordinary playback or ProRes for an editing master. ProRes exports
   include an H.264 viewing copy inside ORVYN; Save file still saves the ProRes master.
   Audio stems and caption files have separate save controls.

Project history & handoff contains Portable project and OTIO interchange. Portable
projects include original media, history and provenance. OTIO carries the supported
timing subset; read its reported effect limitations when moving to another editor.

## Work while a film renders

Editing priority lets waiting editor inference run at the next safe model boundary.
Rendering priority favours waiting film stages. Neither mode interrupts an inference
step in progress. Ordinary timeline editing and CPU exports can run alongside a
model when resources allow. Heavy work queues when memory is insufficient.

In Settings, enable Keep working in the background before closing the window if a
job should continue in the tray. Reopen ORVYN to return, or quit from the tray to stop
the app. A completed stage can be reused; an interrupted inference stage restarts.

## Optional account assistance

Choose Local, ChatGPT sign-in or OpenAI API key in the editor. ChatGPT plan eligibility
and API billing are separate. Complete your own login or enter your own API key in
the app, then choose the content and consent for a cloud request. There is no silent
cloud fallback. Switching assistance providers preserves the edit.

Account credentials stay on this Windows account and are excluded from project
bundles. Sign in again when moving to another computer.

## Installation and current limits

Keep the complete ORVYN-Transfer folder together and run Install ORVYN.exe. Its local
engine and model cache are required alongside the installer. The destination does
not need Node, Rust or Git. A second laptop still needs its own hardware validation.

Set the release repository once in **Settings → GitHub update source**. Choose
**Check GitHub for updates** after finishing your renders and saving your film.
For offline updates choose **Install update from file** and select the signed ZIP.
ORVYN verifies the package and restarts. Updates preserve projects and reuse installed
weights. Releases with different engine requirements need their matching offline kit.

The experimental lip-sync model remains disabled after failing visual acceptance.
Generated characters and actions require take review; automatic file checks cannot
guarantee a coherent performance. Current acceptance results and unresolved work are
documented in PRODUCTION_UPGRADE.md and the reports folder.

## Plan the waiting time

The Film Studio motion budget uses recorded inference times and assumes every shot
needs fresh motion. Expand it to see the reference samples and exclusions. It is
planning guidance, not a countdown: cache reuse can save time, while new keyframes,
voices, music and corrective takes add work. Long shots, power settings and another
computer can change the pace substantially.

LTX is the faster draft option. Wan is slower. Review movement with either engine.
ChatGPT sign-in or an API key can assist with instructions and planning; local video
generation still runs on the laptop and takes the same GPU time.
