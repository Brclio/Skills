# QA and delivery contract

## Default file layout

Use the source video's parent as the delivery root unless the user chooses another location. Determine the source's upright display width and height after applying its rotation and sample aspect ratio. For a portrait source (display height greater than width), the default is four full-length, independently playable masters. 微信视频号、小红书、抖音 share the source-aspect portrait master. 哔哩哔哩 and YouTube share one set of three distinct 16:9 masters, identified as A, B and C. Each platform can use any one of the three. For a landscape or square source, retain the existing single source-aspect master unless the user requests additional formats.

```text
<source.ext>                                  # untouched
videos/<stem>/                               # editable project and evidence
  transcripts/
    <stem>-中文.srt
    <stem>-English.srt
    <stem>-双语.srt
  frames/                                    # encoded review frames and comparison materials
  work/                                      # drafts and rejected variants
  video-qa.json                              # source-aspect master full check
  <edition-project>/                         # one editable timeline/evidence directory per portrait-derived A/B/C
    video-qa.json                            # full check of this exact widescreen file
  publishing-qa.json                         # five-platform Markdown structure/evidence check
  qa-report.json                             # final package QA
<stem>-居中双语字幕-左上章节-置底进度条-<source-resolution>.mp4
<stem>-横版A-<edition-name>-<resolution>.mp4    # portrait-input branch
<stem>-横版B-<edition-name>-<resolution>.mp4
<stem>-横版C-<edition-name>-<resolution>.mp4
封面/
  <stem>-封面-16x9-1920x1080.png
  <stem>-封面-3x4-1080x1440.png
  <stem>-封面-4x3-1440x1080.png
<stem>-五平台发布文案.md
<stem>-交付清单.md
```

Choose each edition name from its actual direction. Preserve an existing approved portrait master byte-for-byte and record its actual path in the delivery manifest alongside the three widescreen paths.

Use `4K` only when the source is actually a 4K raster; otherwise use an honest label such as `1080P`, `1440P`, or the exact dimensions. If any target exists, write a collision-safe sibling such as `-v2`; do not overwrite an approved artifact.

## Automated checks

Run each utility with `--help` before first use. Apply each check to the files requested for this run. If only a portrait-derived horizontal file is requested, use its declared landscape canvas for both the per-file check and any package check.

1. Run `scripts/validate_captions.py` on the three SRTs with `--identity-manifest source/opening-identity.json`. A missing, ambiguous or mismatched identity record fails this check.
2. Run `scripts/media_qa.py SOURCE SOURCE_ASPECT_MASTER --full --fail-on-unexpected-black --json-out <project>/video-qa.json` when delivering a source-aspect master.
3. Run a full check on every requested portrait-derived horizontal file. The default set is A, B and C. For an upright 9:16 source use `scripts/media_qa.py SOURCE LANDSCAPE --landscape-canvas auto --full --fail-on-unexpected-black --json-out <edition-project>/video-qa.json`. For other portrait proportions replace `auto` with the approved, exact 16:9 output dimensions in `WIDTHxHEIGHT` form. The landscape canvas changes the expected output geometry. The remaining source-fidelity checks still apply.
4. Validate the finished five-platform Markdown. For a default portrait package, run `scripts/validate_publishing.py <markdown> --portrait-package PORTRAIT A B C --json-out <project>/publishing-qa.json` with the four actual files in that order. For other deliverable sets, omit the four-file option and verify the requested video links against the actual platform mapping.
5. Re-run the full package check on the verified source-aspect master (or the requested derivative with its declared canvas when delivered alone) with all three covers and the validated publishing Markdown, writing `qa-report.json`. For the default portrait package, include each widescreen master's separate technical and visual result and checksum in the package evidence. Evaluate all four before signing off. Regenerate the affected evidence whenever a checked file changes.

### Technical checks for each delivered master

- Confirm the expected video and audio streams. Record codec/profile, size, bitrate, SHA-256, square-pixel display geometry and color properties.
- Check the source-aspect master against the upright source dimensions and aspect ratio. Check each requested landscape canvas against its declared output raster and 16:9 display ratio. Document how the original picture is positioned and scaled, including how people, actions and demonstrated evidence remain visible.
- Compare first and last displayed frames, duration, timestamps, frame cadence and variable-frame-rate behavior to the source. Allow approximately one source frame of duration tolerance or a documented container/audio-priming difference. Any authorized retiming requires its own chapter, caption and audio-sync checks.
- Verify the intended pixel format, bit depth, range and color metadata, including applicable HDR/Dolby Vision signaling and playback. Check original audio track count, channel layouts, sample rates, program content and sync. Where audio is carried through, compare packet payloads or decoded PCM across the full program. Record any authorized conversion and its measured result.
- Fully decode the source and every delivered file. Investigate output-only black intervals. If an intended new black transition needs an exception to the fail flag, record its time and confirm it visually.

## Visual review frames

At design review, show matched timestamps from all three widescreen directions for a portrait job. Invite corrections to any direction. The upload choice comes after the three full masters are ready. Follow the active workflow's approval step for rendering.

At final review, extract frames from each actual encoded master. Keep each report and contact sheet tied to its file path and checksum. Inspect the following at full resolution.

- first second, including first visible progress state;
- 0.5–1.5 seconds after every chapter boundary, plus the card's actual exit point within one source frame of its designed exposure;
- first cue after every layout change;
- at least one dense Chinese/English cue;
- the longest one-line and two-line caption plus every progress-segment boundary;
- desktop/interface, phone/portrait, person, and proof/result scenes;
- last two seconds and final frame.

Verify the source-aspect master's preset anchors and the approved geometry of each widescreen edition.

- In the source-aspect master, captions are centered and low, the short one-line chapter card is at the extreme top-left for at most 4.2 seconds, and the playhead reaches the bottom edge.
- In each widescreen edition, check the bilingual hierarchy, chapter entrance and exit, direction of progress, and final endpoint against its own design. Record any adjustment for a collision with the source content.
- captions, chapter label, and progress maintain clear spacing;
- face/mouth, pointer, buttons, code, and result UI remain readable;
- no clipped text, bad wrapping, missing glyph, animation half-state, or accidental proxy softness;
- source/output 100% crops retain fine UI detail outside overlay regions.
- the ending has no unexplained freeze, missing tail frame, or audible cutoff;
- the progress fill visibly reaches 100% on the final program frame.
- no privacy mask, blur, censor bar, redaction, or privacy-motivated crop appears unless explicitly requested.

For each widescreen edition, check the full canvas at every meaningful layout state and representative transitions. At the same source times, compare the embedded live picture and any enlargements, labels or supporting visuals with the original. Inspect faces, gestures, key text, source proof, safe edges and the full chain of an important action where present. Verify that visual emphasis follows the spoken subject, and review a matched excerpt with sound to check sync. Compare the embedded source picture with a reference rendered at its intended scale.

Make a labeled A/B/C comparison from the three finished masters at identical time ranges. Use a matched, playable excerpt with original sound when motion or timing distinguishes the editions. For framing differences, source-timestamped side-by-side stills can also show the comparison. Link each full-length file alongside these review materials. Check that the three directions differ meaningfully in framing, use of space, treatment of evidence or viewing emphasis. Three aliases of one encode, title/color swaps alone, and a collection containing only excerpts fail the portrait delivery gate.

Inspect and resolve each automated composition warning against the corresponding frame.

## Approved preset geometry checks

For a source-aspect master with a 16:9 frame, scale the 4K base values in [the approved edit preset](approved-edit-preset.md) and check the following geometry before rendering.

- the caption container and both text lines are horizontally centered within 1px;
- `caption_bottom - progress_band_height` is at least the scaled 30px structural gap, and the scaled hard-shadow clearance is at least 18px;
- `rail_bottom + rail_height <= 1% × frame_height`;
- rail and playhead center lines differ by no more than 1px;
- progress labels, the label-to-rail gap, and the rail all fit inside the bottom band;
- the playhead starts at the left progress margin and reaches `frame_width - margin - playhead_width` on the final program frame;
- chapter cards fit inside the frame at the scaled extreme-top-left anchor and fully disappear after their exposure interval.

For each portrait-derived 16:9 edition, measure caption and progress spacing, readability, timing and final-fill behavior against the composition developed for this recording. See [the portrait-to-landscape guidance](portrait-to-landscape.md).

After encoding, extract a bottom-overlay contact sheet from each master and repeat the checks on the actual displayed frames. Also inspect composition markup/styles and source-versus-output frames for any unrequested blur, mask, censor bar, redaction, or privacy-driven crop.

## Caption checks

- The delivery report records `opening_identity_status`, approved Chinese spelling, approved English/romanized spelling when present, confirmation source, and affected cue ID. The manifest status must be `confirmed` or `not_present`; a present identity may never remain inferred, pending, or ambiguous at delivery.
- The first self-introduction matches that approved identity in the corrected transcript, cue data, Chinese SRT, English SRT, bilingual SRT, composition data, rendered frame, cover copy, and publishing copy wherever the identity appears. Raw ASR evidence remains byte-for-byte unchanged.
- Chinese, English, and bilingual files have identical cue IDs and times.
- No overlap, negative duration, blank cue, cross-chapter cue, or unreviewed high reading speed remains.
- Chinese is visually primary; English is concise and secondary.
- Brand names, versions, technical terms, and numbers match the source.
- Caption boxes avoid real content in every layout mode.

## Cover and Markdown checks

- Cover dimensions are exactly 1920×1080, 1080×1440, and 1440×1080.
- Full-size and thumbnail checks pass for text, identity, hands, devices, UI truthfulness, contrast, and safe crops.
- The delivery report records `cover_mode`; for `house-creative`, it also records the approved preset and evidence/style references, while preservation modes record the exact source asset or timestamp.
- In `house-creative`, compare every ratio against `approved-cover-preset.md`; style drift, topic-text reuse, or a mechanical crop across ratios is a hard failure.
- In preservation modes, compare every delivered cover with the recorded anchor. Unrequested changes to wording, identity, palette, typography, key artwork, or overall visual style are hard failures.
- A preserved cover whose wording or visual claim conflicts with the current fact matrix requires an explicit recorded user decision before it can enter the final package.
- Unrequested privacy blur, blanking, masking, crop, or replacement is a hard failure in every cover mode.
- The Markdown contains all five platforms, stable final paths, accurate chapters, platform-native fields, current source links, and no unsupported claim.
- For the default portrait package, verify that the 微信视频号、小红书、抖音 sections resolve to the same portrait file. Inspect the links in each platform's `### 发布视频` subsection. They use `[label](<absolute path>)`. In the 哔哩哔哩 and YouTube sections, resolve A, B and C to the same three verified widescreen files and check that each platform records its own `待选` or user-confirmed `已选` state. An `已选` line includes the link to the chosen file. A pending choice is compatible with a completed production package after all four masters pass. For a landscape or square input, retain its source-aspect video mapping.
- The Markdown records a current research date, separates official rules from creative inferences, identifies observed search phrases/hooks/tag clusters, and cites direct links to accessible market examples.
- Every platform section includes one recommended title, four or five distinct A/B titles, a recommendation rationale, exact cover mapping, ready-to-paste native copy, relevant tags, a first/pinned comment, and publishing reminders.
- Bilibili and YouTube include verified chapters. YouTube public hashtags and backend tags are separate.
- `publishing-qa.json` passes with no hard failure. “保证爆款”, “必爆”, “100%成功”, “全网最强”, and similar unsupported promises are hard failures; “高点击潜力” is allowed when framed as a testable candidate rather than an outcome.

## Final handoff

Do not report completion while a required artifact or hard gate is missing. The final response must be self-contained and include:

- clickable absolute paths to every full-length master, the three SRTs, three covers, publishing Markdown, publishing QA report, whole-package QA report, delivery manifest, and editable project;
- for the default portrait package, a concise comparison of how A, B and C present this source, links to the matched comparison, and a platform-to-file table that preserves both horizontal platforms' actual selection states;
- a path to the independent QA evidence for each full-length file, with its checksum and outcome;
- inline previews of all three covers;
- a short measured summary of source versus each output's dimensions, frame rate, duration, audio, color, decode status, subtitle cue count, and cover dimensions;
- any intentional deviation or remaining non-blocking caveat.

Keep failed renders and rejected covers under the project `work/` area so they cannot be mistaken for final deliverables.
