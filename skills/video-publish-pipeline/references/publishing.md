# Five-platform publishing package

## Research first

Read and follow `video-platform-publishing`, including its platform-guideline and market-research references. Browse the web on every run because platform rules, labels, limits, and category conventions change. Prefer official platform sources for exact policy or specification claims, and use recent comparable content only to infer title, description, publishing, and cover-density patterns. In `house-creative`, those patterns may refine hook density but must not change the approved cover system. In preservation modes, do not restyle the delivered cover.

Record the research date and direct source links in the final Markdown. Clearly separate official requirements from inferred creative patterns. Search for three to five discoverable same-topic examples and three to five same-format examples across the target platforms; if a platform blocks public search, record that limitation and use accessible adjacent examples instead of pretending inaccessible posts were verified. Prefer recent examples, but retain an older example only when it demonstrates a durable pattern.

Before drafting, write a compact market-method section that records:

- the recurring search phrases users actually type;
- the hook families found in current examples, such as problem, outcome, proof, audience, checklist, comparison, or caveat;
- title structures worth testing without copying a single creator;
- high-signal description openings and platform-native CTA patterns;
- a small relevant tag cluster, excluding unrelated trending tags;
- which findings are direct observations and which are creative inferences.

Market examples are evidence for method, not a source to imitate line-for-line. Do not copy a competitor title, description, cover, or tag block.

## Shared factual core

Use the final transcript, fact matrix, verified chapter timestamps, final cover filenames, and the actual paths and QA results for the delivered video masters. Keep the same facts and caveats everywhere, but rewrite tone and structure for each platform.

Do not:

- invent results, links, download locations, coupons, sponsorships, credentials, or compatibility;
- use absolute claims such as “全网最强”, “永久可用”, “100%成功”, or “万能” without evidence;
- imply official affiliation or encourage piracy, unauthorized reposting, policy evasion, or traffic diversion;
- stuff irrelevant trending tags or promise a viral outcome.

## Video file mapping

Read upright display geometry from the source probe and verify the final files in the delivery manifest. When the upright source is portrait (height greater than width), put a `### 发布视频` subsection in each platform's section. Use Markdown links in the form `[label](<absolute path>)`. Keep the angle brackets around the path, including when filenames contain spaces, and use the actual finished video filename.

| Platform | Files and status to record |
| --- | --- |
| 微信视频号、小红书、抖音 | In each section, link the same finished source-aspect portrait master as its upload file. |
| 哔哩哔哩 | List the three shared, full-length 16:9 masters A, B and C with their actual paths and brief descriptions of the visual differences. Record this platform's selection state. |
| YouTube | List the identical A, B and C files. Record YouTube's selection state independently, even when it matches Bilibili's. |

Each horizontal platform's subsection lists `[横版 A](<absolute path to A>)`, `[横版 B](<absolute path to B>)` and `[横版 C](<absolute path to C>)` using the real paths. Put the state on its own line. Use `待选` while the user is comparing files. Once the user specifies a choice, record it on the same line as its file link, for example `已选 [横版 B](<absolute path to B>)`, and update the delivery manifest. A user can choose different editions for the two platforms. If the user chooses one edition for both, record it for both. Retain the links to all three finished files in either case. Keep any editorial recommendation separate from the recorded choice. A still, cover or comparison excerpt belongs with the review links. Each upload entry points to the corresponding full program.

For a landscape or square source, retain the existing source-aspect master mapping unless the user specifies a different deliverable. When an explicit user instruction changes the platform or edition set, describe the files actually delivered under that instruction.

## Markdown deliverable

For each of 微信视频号、哔哩哔哩、小红书、抖音、YouTube include:

- one recommended title;
- four or five A/B titles that test genuinely different angles: problem, outcome, proof, audience, search intent, or caveat;
- one short recommendation rationale naming the intended search phrase and click trigger;
- the mapped video file or files and, for the portrait-derived widescreen choices, the platform's selection state.
- cover ratio, exact final file path, and short cover copy;
- ready-to-paste body/description;
- platform-native topics, hashtags, or backend search tags;
- a pinned/first comment when that surface currently exists;
- one to three publishing reminders, including disclosure or rights notes when relevant.

Also:

- Put real search language early in titles, with one main hook per title.
- Lead descriptions with the result, then steps, limitation, and responsible-use boundary.
- Adapt the same fact core to the platform instead of pasting one generic paragraph five times: Bilibili and YouTube should be search-rich and structured; Douyin should open with one tension or curiosity gap; 微信视频号 should prioritize trust and practical context; 小红书 should be saveable, scannable, and checklist-oriented.
- For Bilibili and YouTube, generate chapter lists from the verified full-length timeline. With a shared source timeline, check those timestamps against all three widescreen editions. If the user has requested an alternate edit with different timing, label its corresponding chapter list and use it when that file is selected.
- For YouTube, separate public hashtags from backend tags.
- Map each platform to an existing delivered cover rather than promising a missing file.
- In `house-creative`, report only the exact wording visible in the verified final cover; do not substitute an unrendered title variant.
- In `preserve-asset` or `preserve-frame` mode, report the unchanged cover wording actually present in the delivered image. If the image contains no cover wording, write `无新增封面文案`; do not invent replacement copy or propose a visual restyle inside the publishing Markdown.
- Add a short cross-platform fact-consistency checklist and a sources section.
- Label the output as a researched high-click-potential package, never as a guaranteed viral formula.

Write the result as `<stem>-五平台发布文案.md` next to the source. On a default four-master portrait delivery, run `scripts/validate_publishing.py <markdown> --portrait-package PORTRAIT A B C --json-out <project>/publishing-qa.json`. Supply the four actual final video paths in that order and quote paths containing spaces. For the existing single-master route, use `scripts/validate_publishing.py <markdown> --json-out <project>/publishing-qa.json`. Fix each hard failure and preserve the report. Check the platform selections against the delivery manifest. Uploading or publishing requires separate authorization.
