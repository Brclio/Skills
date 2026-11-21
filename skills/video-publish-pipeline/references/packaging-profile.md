# Packaging profile

Use [the approved edit preset](approved-edit-preset.md) for the source-aspect master. When upright display height exceeds display width, also use [the portrait-to-landscape guidance](portrait-to-landscape.md) to design three separate 16:9 compositions. Derive chapters, cue timing, claims, action areas and supporting imagery from the current video.

## Preserve the program

- Preserve story order, source ranges, total duration and original sound in every version. Keep the source-aspect master in its native framing; retain its original grade and sound mix unless specifically asked to change them.
- In the portrait-derived landscape versions, fit the live source proportionally within each designed frame. Supporting close-ups may crop source frames to show specific evidence; keep the main action and speaker intelligible. Plan side backgrounds and motion around what the speaker is showing.
- Preview proxies may be smaller. Each final composition reads the original source independently to avoid embedding an earlier master’s captions, progress graphics or compression.
- Overlay rendering requires video re-encoding. Use a visually transparent/high-quality encode rather than claiming bitstream identity.
- Preserve source geometry in the source-aspect master, accounting for rotation and pixel aspect ratio. In A/B/C the output geometry is a declared square-pixel 16:9 canvas. Every version preserves frame cadence, pixel depth, chroma fidelity, color range and color intent, including HDR when present.
- If audio is untouched, prefer copying the original audio stream into the master. If the composition path requires re-encoding, preserve sample rate and channels and use a high-quality bitrate.

## Chinese-first bilingual captions

- Chinese is the first and visually dominant line. English is secondary, shorter and lighter. In the source-aspect preset, English is about 55%–65% of the Chinese font size. In A/B/C, choose metrics and positions suitable for each design and verify the hierarchy at playback size.
- Keep a cue semantically complete. Typical duration is 1.2–4.5 seconds; avoid more than two Chinese lines. English may condense rather than mirror every filler word.
- Use approximately 10 Chinese characters/second as a review threshold, not a blind deletion rule. Listen and split or shorten when comprehension suffers.
- Align Chinese, English, and bilingual cue IDs and timestamps exactly. Never allow overlaps, negative duration, blank translation, or cross-chapter cues.
- Use fonts proven to contain all Chinese and Latin glyphs. Validate names, versions, code terms, acronyms, punctuation, and numerals.
- In the source-aspect preset, default to Alibaba PuHuiTi 2.0 SemiBold for Chinese and PingFang SC Regular for English. Inspect alternative typefaces for fit and glyph coverage.

## Source-aspect master layout

- For 16:9 landscape, apply the 3840×2160 base values in `approved-edit-preset.md` and scale them linearly to the source display height. Do not substitute generic normalized values when the approved preset applies.
- Keep the caption block horizontally centered with both text lines centered. Keep its lower edge at the preset position; first shorten, rewrap, or narrow a cue before moving the whole block.
- Keep the chapter card at the extreme top-left. Shorten a long chapter title rather than growing the card across the frame or relocating it to the center/bottom.
- Keep the progress band at the frame bottom, the rail approximately 6/2160 of frame height above the bottom, and the playhead touching the bottom edge.
- For portrait, square, or materially non-16:9 footage, preserve the same palette, typography, top-left chapter anchor, centered bilingual-caption hierarchy, and bottom progress behavior. Recompute widths from the actual safe region without cropping the source, then require representative-frame review.

## Content-aware placement

1. Mark occupied regions for face/mouth, phone, active pointer, buttons, code, charts, and proof/result UI.
2. For the source-aspect master, keep the approved centered caption position unless a real critical-content collision is visible. Prefer shortening, narrowing, rewrapping, or reducing padding before moving it. In each landscape derivative, reserve an appropriate area for both languages and verify it against that version’s live image and supporting evidence.
3. If an exception is unavoidable, change only at a stable visual transition and keep the exception consistent across the scene. Do not make subtitles jump cue by cue.
4. In the source-aspect preset, keep the chapter card top-left; reduce exposure or scale before considering relocation, and record any relocation as a preset exception.
5. Check full-resolution readability and a phone-size preview.

## Chapters and progress

- Derive chapters from semantic tasks and visible operations. A 3–8 minute tutorial often yields 4–10 chapters, but content decides.
- Chapter ranges must cover the complete program without gaps or overlaps. For portrait runs, lock the same cue and chapter timeline across the portrait master and all three landscape candidates.
- The following card placement and segmented rail specify the source-aspect preset. Landscape candidates can express chapter and progress information in their own designs, synchronized to that shared timeline.
- Show the compact top-left chapter card for `min(4.2 seconds, chapter duration)` from each chapter boundary.
- Keep chapter graphics at the approved top-left anchor; do not create a centered or bottom chapter title.
- Do not add a separate persistent stage label. The segmented progress labels carry persistent chapter context.
- Calculate chapter ticks and progress from exact program time. The progress fill begins at the first frame and reaches 100% on the final frame.

## Delivery canvases and export

- Match source display dimensions in the source-aspect master. On a default portrait run, deliver that portrait file for 微信视频号、小红书、抖音 and all three full-length A/B/C landscape files as a common choice set for 哔哩哔哩 and YouTube. Square and landscape sources keep their source-aspect delivery unless the user requests other canvases. Select the landscape resolution according to the source and [the landscape canvas guidance](portrait-to-landscape.md).
- Match source frame cadence across all renders. Preserve variable-frame-rate timing when possible. If a stable CFR master is required, match the effective cadence, preserve duration/timestamps, and document the conversion. Label actual output resolution and preserve the source's resolution class.
- Preserve compatible pixel format and color tags. If the source is 10-bit or HDR, use a compatible pipeline and verify it explicitly.
- Preserve duration within about one source frame. Account for audio priming or container metadata before declaring a mismatch.
- Bitrate alone does not prove clarity. Inspect source and output crops at 100% scale, especially small UI text, hair, edges, and fine patterns outside overlay regions.
- Use a broadly compatible high-quality delivery codec unless the user specifies another. Record codec/profile, size, and bitrate in the QA report rather than hardcoding one encoder setting for every source.
