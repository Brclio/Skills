# Workflow and phase gates

## A. Intake and source baseline

1. Resolve the exact source video and its output root.
2. Preserve the source byte-for-byte and compute SHA-256.
3. Probe width, height, display orientation, sample/display aspect ratio, frame rate, duration, video codec/profile, pixel format, color primaries, transfer, matrix, audio codec, sample rate, channels, and stream durations.
4. Fully decode the source. Stop if it is corrupt or its audio/video durations are not usable.
5. Detect existing burned-in captions, multiple languages, sensitive UI, QR codes, account names, and private notifications for placement and review. Detection does not authorize masking, blurring, cropping, or redaction.
6. Extract representative frames: opening, ending, each major visual change, desktop/UI operation, phone operation, person, and result/proof screens.
7. Resolve `cover_mode` plus the cover evidence and style anchors using `covers.md`. Default a new full-pipeline video to `house-creative`.
8. Record the upright display width and height after resolving pixel aspect ratio and rotation. When display height exceeds display width, plan one portrait master for 微信视频号、小红书、抖音 and one shared set of three full-length 16:9 candidates (A, B and C) for 哔哩哔哩 and YouTube. Read [the portrait-to-landscape brief](portrait-to-landscape.md) for those candidates. Square and landscape sources retain the single source-aspect master by default. Apply explicit user overrides to the planned deliverables.

Gate: the source is uniquely identified, fully decodable and protected from overwrite. Record the output plan and cover anchors. Each final composition must read the original media.

## B. Fact matrix

Before writing any outward-facing text, record:

- subject, version, audience, and one-sentence promise;
- actual steps and results shown;
- differences between devices, platforms, editions, or plans;
- output formats and prerequisites;
- limitations, unsupported cases, uncertainty, and safety or rights boundaries;
- real visual proof available for covers;
- disclosures required for AI-generated, marketing, sponsored, reposted, or opinion content.

Every important subtitle repair, chapter title, cover claim, title, and description must agree with this matrix and be traceable to transcript or frame evidence.

Gate: no invented feature, result, discount, credential, link, or capability remains.

## C. Transcript, chapters, and bilingual captions

1. Prefer an existing timed transcript when it is reliable; otherwise run the best available ASR on the original audio.
2. Run the opening-identity confirmation gate before any translation or composition work:
   - isolate and review at least the first 15 seconds, including any “你好，我是…” or equivalent self-introduction;
   - compare the heard name with explicit user wording, creator/profile metadata, prior approved spellings, visible account/brand text, and reliable project evidence;
   - treat an explicit user-provided spelling or correction as authoritative and already confirmed;
   - otherwise, if an opening identity is present, show one concise confirmation prompt containing the candidate Chinese opening cue and its English/romanized version, then wait for the user before proceeding; do this even when ASR confidence is high;
   - if no opening self-introduction or identity is present, record `opening_identity_status: not_present` and continue without asking;
   - write `source/opening-identity.json` with `opening_identity_status`, approved Chinese spelling, approved English/romanized spelling when used, confirmation source, affected cue ID, and the exact approved Chinese and English cue text;
   - keep raw ASR outputs unchanged and apply the approved spelling only to corrected transcripts, cue data, SRT files, composition data, covers, and publishing copy.
3. Repair Chinese semantics, names, brands, versions, product terms, and code/English terms before translation. Listen again around every low-confidence or identity-critical word.
4. Segment by meaning and visual action. Do not let a cue cross a scene, chapter, or speaker change.
5. Lock the Chinese timing, then write concise natural English against the same cue IDs and times.
6. Export three artifacts: Chinese SRT, English SRT, and bilingual SRT.
7. Run `scripts/validate_captions.py --identity-manifest source/opening-identity.json` and repair all hard failures. Review reading-speed warnings manually.

Gate: `opening_identity_status` is `confirmed` or `not_present`; a confirmed identity is identical across every derived artifact; cue identity and timing match across languages; no overlap, empty cue, broken terminology, or caption hiding a critical action remains.

## D. Composition and review render

The default route is described below. When the user specifies a different set, build, verify and deliver only those outputs.

1. Create chapters from content, not from a fixed count or duration template.
2. Build the source-aspect master with the centered low bilingual captions, brief extreme-top-left chapter cards and bottom-aligned segmented progress specified in [the approved edit preset](approved-edit-preset.md). Preserve its anchors; first narrow or rewrap captions to free critical content. Record any unavoidable collision adjustment.
3. Under the default portrait route, develop A, B and C as independent full-program compositions using [the landscape guidance](portrait-to-landscape.md). Derive the photographic evidence, placement of the live picture, surrounding graphics, cue styling and motion for each from this video. All three use the same program order, source sound, bilingual cue timings and chapter boundaries as the portrait master.
4. Generate review frames for every planned composition before its full render. Include the opening, every chapter boundary, the first frame after each layout switch, dense captions, phone/desktop scenes when present, the last two seconds and the final frame.
5. Inspect those frames at full size and at likely phone-feed size.

Gate: check the source-aspect master against its approved anchors. In each portrait-derived landscape composition, check the designed caption positions, framing, evidence-to-speech alignment, motion and chapter/progress behavior. Every version must preserve bilingual readability, keep important action visible and reach its final progress state. Follow the active editing skill’s preview requirements. In the default portrait package, use previews to correct the planned compositions and deliver all three completed landscape candidates for the user's choice. Honor an explicitly preview-only request.

## E. Masters and verification

1. Render the source-aspect master at the original display resolution and orientation. If a verified portrait master already exists and this run adds landscape versions, retain it byte-for-byte. Render each complete 16:9 candidate from the original media at its planned landscape canvas. Match source cadence, duration, depth and color intent throughout.
2. Preserve source audio streams when technically possible. Where re-encoding is required, maintain sample rate, channel layout and high quality.
3. Run `scripts/media_qa.py` with `--full --fail-on-unexpected-black` on the source and source-aspect master; save `video-qa.json`. For each portrait-derived candidate, use the landscape canvas check and a separate QA report as specified in [QA and delivery](qa-and-delivery.md). Document any intentional new black transition before accepting it.
4. Compare fine detail in unobstructed regions, including source imagery at its intended display scale in each landscape composition. Inspect encoded frames and transitions from every final file.
5. Review unexpected black frames against the source rather than treating every intentional black scene as a failure.

Gate: no decode error, no unexplained duration drift beyond roughly one source frame, no unintended black/frozen tail, and no material clarity or color regression.

## F. Covers, platform package, and handoff

1. Produce covers only after `cover_mode`, the fact matrix, and usable source frames are ready. In `house-creative`, use the approved cover preset and current evidence; in preservation modes, change only what the user authorized.
2. Generate platform copy only after final filenames and chapter timestamps are stable. For the default portrait package, list the portrait master in each of its three platform sections and the same three selectable landscape files for both 哔哩哔哩 and YouTube. Keep the cover mapping separate from the video mapping. Browse current official guidance and comparable works, record the research date and direct links, then derive native copy, titles, tags, comments and chapters.
3. Validate the publishing Markdown using the package-specific invocation in [QA and delivery](qa-and-delivery.md). Fix every hard failure.
4. Re-run `scripts/media_qa.py --full --fail-on-unexpected-black` on the source-aspect master with the finished covers and validated publishing Markdown when these are in scope. If only a derivative was requested, check the delivered derivative with its declared canvas. Save `qa-report.json` and verify the separate reports for every planned landscape output as described in [QA and delivery](qa-and-delivery.md).
5. Verify all final files, write the delivery report, and keep failed variants outside the final delivery locations.
6. Return absolute clickable file paths and show the three cover images inline.

Gate: the final package contains every planned and verified full-length master, three SRTs, three exact-size covers, market-researched five-platform Markdown, QA reports and retained editable compositions. In a default portrait run, all four playable files must be available together before requesting the user's selection.
