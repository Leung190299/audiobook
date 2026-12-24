---
name: generating-audiobook-video
description: Use when asked to produce, render, upload, or schedule a finished audiobook video (MP4) or its Shorts for this project — e.g. "tạo video truyện", "làm video hôm nay", "chạy truyện #42", "dựng lại video", "đăng short", "up lên YouTube", "chạy full pipeline", "đổi video nền", "làm lại avatar/linh vật". Covers the daily story-bank run, the branded on-screen layout, background videos, the frog mascot, uploads and the nightly Shorts job.
---

# Generating an Audiobook Video

## What the channel ships (since 2026-10-05)

One **~20 min long video per day (18–22 min since 17/11; was 35–50)** + **3 Shorts** (2 scheduled, 1 kept in stock) — **never more than one long video uploaded per day**, Vietnamese family-drama stories read by TTS. The look copies the *layout* of top audiobook channels (reference: Dứa Audio, 2.38M views on a 38-min video) — **never their branding**:

```
┌──────────── 1920 x 1080 ─────────────┐
│ 🐸 vẫy tay │                │ 🐸 đọc truyện│
│            │  VIDEO "THỦ    │  Audio       │
│ Đăng ký    │  CÔNG" GIỮA    │  Truyện      │
│ kênh, 20h  │  (lặp suốt     │ Truyện hư cấu│
│ mỗi tối    │   cả tập)      │ ...do AI tạo │
│ 🐸 kính râm│                │ 🐸 kính râm  │
└──────────────────────────────────────┘
```

- **Static frame start to end.** No burned-in captions, chapter titles, avatar, waveform, hook text or end card. Viewers who want captions turn on YouTube's auto-captions. The cold open still *plays* (it is an audio edit); only its text overlay is gone.
- **Centre = a background video**, picked at random per episode from `assets/backgrounds/`. The centre box follows the clip's aspect ratio: vertical clips (most Douyin clips) show uncropped and the side panels widen; landscape clips are capped at 66% of the width and cropped at the sides.
- **Side panels = channel brand**: cream background, two **frog stickers** per panel. Left: "Đừng quên Đăng ký nhé!" sign, card "Truyện mới 20h mỗi tối", "Like nhé!". Right: the "AUDIO TRUYỆN" logo sticker (it carries the channel name — no name text any more), the fixed AI disclosure card, the headphones-reading frog.
- **One mascot everywhere**: a chubby green frog wearing a Vietnamese conical hat (*nón lá*). It is on the avatar, every thumbnail and both side panels. Since 07/10 panels and thumbnails use the channel's own 4×4 sticker sheet (`assets/brand/sticker-sheet.webp`), not FLUX drawings. It was designed (spec 24/09) to differ from competitors' white duck / capybara — do not swap it for a competitor-looking character.

**Output quality**: long video renders at **1920×1080** (was 1024×576 until 05/10 — SD, and it threw away over half the vertical detail of the 1024–1280 px Douyin sources). Remotion's intermediate frames are JPEG 95 (`backgrounds.RENDER_JPEG_QUALITY`; default 80 smeared text edges). 1080p renders ~33% slower than 576p. `BrandPanel` scales all its size clamps by `height / 576`, so changing the frame size keeps the layout.

Layout code: `remotion/src/MainVideo.tsx` → `BrandedLayout.tsx` (centre box width) → `BrandPanel.tsx` (panels, colours, AI text) + `BackgroundVideo.tsx` (looped centre clip). Shorts (`ShortVideo.tsx`) keep their own older layout: 3-second hook text + CTA card. **Since 08/11 Shorts burn no captions either** (channel request); `props.captions` is still sent by stage 7 but not drawn.

## Run it

```bash
./run_daily.sh                 # next story from the bank, build only (no upload)
./run_daily.sh --story 42      # a specific story id from data/story_bank.json
./run_daily.sh --dry-run-pick  # print the next 7 days' picks, build nothing
./run_daily.sh --upload        # build, then upload long video + Shorts
./run_daily.sh --no-keywords   # skip stage 0 keyword research, pick straight from the bank
```

`launchd/com.lee.audiobook.daily.plist` runs `./run_daily.sh --upload` at **09:00 daily: build, then upload** (since 26/10, at the channel's request — before that uploading was a deliberate human checkpoint). Remove the `--upload` line from the plist to go back to build-only. Upload needs a live OAuth token; in Testing mode it dies every 7 days.

**Prefer `run_daily.sh` over driving stages by hand.** Each stage prints the path the next one needs; `run_daily.sh` parses those lines with BSD `sed -E`. **Changing any stage's `print()` silently breaks the chain** — update the pattern in `run_daily.sh` and `tests/fake_stage.sh`, then run `uv run pytest tests/test_run_daily.py` (~5 s).

## Stages (measured 03–05/10 on an M4 / 16 GB)

| # | Module | ~Time | Notes |
|---|--------|-------|-------|
| 0 | `keywords.cli` | ~4 min (+ model) | **Since 10/11, on by default for `--story auto`.** Collects YouTube VN search suggestions around the channel's 45 seeds (free; 15 core + 30 niche seeds added 12/11) and the 50 latest videos of ~16 competitor channels (Data API, cached 7 days in `output/keywords/`), scores each phrase 0–3 on Cầu / View / Giọng / Mới (`config/keywords.yaml`), and takes the best phrase not used in 30 days. If a bank story's **title** already carries the phrase, that story is picked; otherwise the model writes a new bank record (title must contain the phrase, ≤60 chars, no "Trọng Sinh"/"Cô Út" start ("Tôi" allowed since 24/12: 3 of the 5 top outliers in the niche open with it); hook, premise, twist, question, thumb keyword) into `data/story_bank.auto.json` (gitignored, ids from 1000) and stage 1 runs on it like any bank story. Exit 3 (no phrase above `min_score`) or any failure → warning, then the old `--pick` path. `--no-keywords` / `AUDIOBOOK_KEYWORDS=0` skips it. `uv run python -m keywords.cli --dry-run` prints the scoreboard without writing anything. |
| 1 | `scripts.cli --story <id>` | ~15 min (Claude) / 2 min (Gemini) | Writer chosen by `STORY_LLM` (`claude` / `claude-cli` / `gemini` / `relay`, `--llm` overrides; unset → Claude when `ANTHROPIC_API_KEY` is in `.env`) — `scripts/llm.py`. Claude = `claude-opus-5-5`, effort `high`, one multi-turn conversation with prompt caching, server-side refusal fallback. Title, hook, comment question, thumb keywords come **from the bank**, not the model. Approved outline → chapter N follows line N, but **chapter headings come from the model** (outline lines are internal notes like "Miếng hài: …"). |
| 2 | `tts.cli` | 5.5 min | VieNeu-TTS, ONNX on CPU. |
| 3 | `images.cli` | 31 min | **Skipped whenever `assets/backgrounds/` has a video** — long video and Shorts both run on background video. Only runs (FLUX via mflux) as the fallback when that folder is empty. |
| 4 | `episodes.cli` | 27–41 min | Remotion render; picks the background here. Images arg is optional — omitted when stage 3 is skipped. |
| 5 | `thumbnail.cli` | seconds | Frog sticker left + `thumb_text` right in Anton, keywords coloured. Since 26/11 `thumb_text` is a line of ≤8 words written in stage 1 that must differ from the title (`scripts.text_tools.pick_thumb_text`); if the model repeats the title it falls back to the title. Stickers come from the topic's `thumb_stickers` (A, B) in `scripts/topics.py` — no FLUX. |
| 6 | `metadata.cli` | 5 s | Minimal description (below). Renames the mp4 to the title slug. |
| 7 | `shorts.cli --script` | 1–2 min | 3 Shorts from `short_beats`, each on its own background video (vertical clips preferred). **Failure only warns**, never fails the run. |
| 8 | `upload.episodes_cli` | — | Only with `--upload`. |

## Stickman renderer (27/11/2026)

`AUDIOBOOK_RENDERER=stickman` in `.env` (default `frame`; full format only) replaces stages 3–7 with **Stage 4s**: `run_daily.sh` hands the stage-1 script and stage-2 audio to the stickman kit at `STICK_KIT` (default `../lemo/stickman/kit`, skill `making-stickman-story-video`): `kit/stick import story-<id>-<time> --script … --audio … --story-id <id>` then `kit/stick auto <story>` (= `autoboard`: the channel's `STORY_LLM` writes cast, storyboard and speak table and fills `story.json`; `draw`/`wait`: ~150 images at ~3 min each, 7.5–9.5 h; `render --no-mouth`; `check`; `package`). `auto` prints the same `Danh sách:` / `Video full đã đổi tên:` / `Đã lưu thumbnail:` / `Đã render 1 video` lines as stages 4–6, so stages 8–9 (stock, 20:00 release) are untouched; logs are `04s-import.log` and `04s-stickman.log`. A 09:00 run finishes around 17–19 h; `upload.release` still schedules the same evening when it is in time.

The automatic mode skips the two human stages of the kit (looking at every image, mouths): expect ~10% faulty images and no lip movement. To review: `kit/stick sheet <story>`, fix with `redo`/`croptop`, `render`, `package`, replace the file in Studio. Never start a second drawing loop while the pipeline is drawing (16 GB).

## Distribution fixes after the 07/12/2026 diagnosis

`/yt-diagnose` on both channels (log: `~/.claude/youtube/diagnose-log.md`): every long story is stuck at step 1, not shown. Main channel 9–57 impressions per story since publish (CTR 2–12 % when shown); Xóm Que 0–5. Old Shorts were the only thing YouTube still surfaced (130–2,800 impressions each) but nobody clicked the same-template "Trích đoạn N/3". Three rules from that day (two-week trial, re-read around 21/12):

- **Stage 0 prefers phrases people actually type.** `min_demand: 2` in `config/keywords.yaml`: phrases whose Cầu column is ≥ 2 are tried before every other passing phrase; when none is left the log says `CẢNH BÁO: hết cụm cầu từ 2` and the old order continues. A phrase whose core (without "truyện audio" / "nghe truyện" / "truyện về") is 2–5 words must OPEN the title verbatim (`keywords.prompts.title_opening`, enforced in `validate_story`); longer phrases, or ones starting with a banned title start, keep the old "contains the keywords" rule.
- **One hook Short per episode: `AUDIOBOOK_SHORTS=hook`.** Stickman renderer only: `kit/stick autoboard` writes one entry in `story.json` → `shorts` (sentence 1 up to the last sentence ending before second 38, two hook lines and its own title from the model), `package` renders it with `"keep_title": true`, `run_daily.sh` reads `shorts_prefix` from the kit's index and passes `--shorts-prefix`; `upload.series_cli` then keeps the Short's own title instead of "<story> — Trích đoạn 1/1"; `upload.release` schedules it 5 minutes after the long video. `AUDIOBOOK_SHORTS=1` is still the old three excerpts (frame renderer, stage 7); `0` is no Shorts.
- **Xóm Que is paused.** `AUDIOBOOK_RELEASE_WEEKDAYS_XOMQUE=nghi` in `.env`: the director sees no free evening on that channel and cannot pick it. Do not build new episodes for it until the user lifts the pause.

## Cadence: 3–4 stories a week, no Shorts (channel review 19/11/2026)

The 17/11 fixes were not enough (28-day views 48.9k → 20.8k; long videos get a few hundred impressions each; the 2017 karaoke video carries the channel). As a two-week experiment from 19/11:

- `AUDIOBOOK_RELEASE_WEEKDAYS=0,2,4,6` in `.env`: `run_daily.sh --upload` exits early on other weekdays and `upload.release` only schedules onto those weekdays (a video scheduled on another day is unscheduled back to stock). Manual builds (`--story N` without `--upload`) still run any day, but the upload guard (one long video per day) still applies.
- `AUDIOBOOK_SHORTS=0`: stages 7/7b are skipped, no `--shorts-prefix`, `upload.release` schedules no Shorts and `scripts.post_shorts` exits at once. The ~500 same-template "Trích đoạn" Shorts were a mass-production signal.
- Stage 0 rejects a title whose first three or last three words match an existing title (`keywords.story.title_template_clash`): "Bác Họ Đòi…" ×2 and "Sau Khi Trọng Sinh Đòi Lại Đất, Tôi Lôi…" ×2 were flagged by the review.
- Compare impressions per story in Studio after two weeks (from 03/12) against the current few hundred. Impressions are not in the Analytics API.

## Length, opening and anti-bulk rules (channel review 17/11/2026)

The review found the channel choked on hook/script (42-min videos watched 2:42 on average) and on mass-production signals (9+ uploads in a day on 21–27/10, ~500 same-template Shorts, keyword-stuffed descriptions). Rules now enforced in code:

- **~20 min per episode**: `scripts/prompts.py` `FULL_TARGET_MINUTES = (18, 22)`, 7–9 chapters (target 8). Word targets derive from `TTS_WORDS_PER_SECOND` × the `speed` in `config/voice.yaml` (measured 17/11: ~5.05 words/s at 1.15). QA (`scripts/qa.py`) rejects a full script outside 95 %–125 % of that range or outside 7–10 chapters. Do not pad to 42 minutes.
- **30 s straight into the title's scene**: chapter 1 prompt gets `title_scene_rule(title)` — the first 150 words must be the villain doing exactly what the title says; no lead-in, no flash-forward. The prologue is off (above).
- **One long video per upload day**: `upload.episodes_cli` refuses a second full-format upload on the same `date` in `output/metadata/index.jsonl` (`--allow-second` overrides). `upload.release` already schedules one evening per video.
- **Descriptions**: long videos use `build_full_description` (hook, AI notice, summary, side question, playlist, CTA, chapters, hashtags) — never the old "Keywords:" line. Each Short's description opens with its own dialogue line, then a story line that rotates by part number (`shorts.storage.SHORT_STORY_LINES`), the full-video link and the story's question. `uv run python -m metadata.redescribe --all --shorts` rewrites old uploads (51 quota units per video).

After stage 7, `run_daily.sh` records `shorts_prefix` into the metadata index and marks the story `built` in the bank (see Gotchas).

## Tension curve: low point, showdown, payoff (08/12/2026)

The user listened back and found the stories had no climax. Story 1014 showed why: the whole confrontation sat in one ~800-word chapter, the wrongdoer went silent at the first piece of evidence, the deciding proof was produced by an uncle (`tôi` did nothing to get it), `tôi` was calm and in control from chapter 1, the consequences were one narrated sentence, and the last chapter was 670 words of tea. Rules now in the prompts:

- **Chapter roles by position** (`scripts.prompts.tension_role`): 1 = opening, middle = escalation, third from last = **ĐÁY** (the wrongdoer wins the biggest round in public, `tôi` loses something concrete, no comeback, no "nhịp sảng"), second from last = **ĐỐI MẶT** (one continuous scene, evidence one piece at a time, the wrongdoer counterattacks at least three times with different tactics and swings the room once; stops just before the deciding item is opened), last = **HẠ MÀN** (the item opens, consequences are acted out on the spot, only the last ~100 words are the warm ending).
- **Every middle chapter ends on a new threat**, never on `tôi` feeling ready. A small win is always answered by the wrongdoer.
- **The deciding proof is planted earlier and exists because of something `tôi` did** (a call, a copy requested, the right person invited). Nobody stands up to rescue `tôi`.
- The outline prompt carries the same map (`TENSION_OUTLINE_RULE`) and asks each chapter summary to end with `Cuối chương: …`. Stage 0 (`keywords/prompts.py`) asks the premise for what `tôi` stands to lose and the twist (`TWIST_WORDS` 200–300) for four beats: low point, showdown with three counterattacks, reversal earned by `tôi`, consequence.
- A bank story with a hand-approved `outline` keeps the old last-two-chapter rules (`tension=False`); its outline already fixes the rhythm.
- Mechanical checks cannot tell a flat climax from a good one. After changing these prompts, draft one story and read the last three chapters.

## Claude writes it itself: `STORY_LLM=claude-cli` (14/12/2026)

On 13/12 the backup run died at stage 1 (Gemini wrote 4,293 words, the floor is 5,225), the Claude API key was still rejected and the relay needs someone at the keyboard. The user's answer was "bạn hãy tự viết". `STORY_LLM=claude-cli` makes stage 0 and stage 1 call headless Claude Code (`claude -p`, the same binary `scripts/director.sh` uses) with the subscription that is logged in on this Mac: no API key, no cookies, works unattended.

- One chat session of the pipeline = one Claude Code session: the first turn sets `--session-id <uuid>`, later turns `--resume` it, so each chapter remembers the outline and the chapters before it. Prompts go in on stdin.
- It is a writer only: `--tools ""`, `--strict-mcp-config`, `--setting-sources ""` (no hooks, no plugins), `--disable-slash-commands`, and `--system-prompt` replaces Claude Code's coding prompt. It runs in `~/.cache/audiobook-claude-cli` (`STORY_LLM_CLI_DIR`), outside every project, so no CLAUDE.md or project memory leaks in.
- `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` are removed from the child's environment. `.env` still holds the rejected key; if it leaked through, `claude` would use it instead of the subscription and fail with 401.
- Model and effort are Claude Code's defaults on this machine unless `STORY_LLM_CLI_MODEL` / `STORY_LLM_CLI_EFFORT` are set. `STORY_LLM_CLI_BIN` pins the binary (a wrong path is an error, it is not searched further); unset, it is looked up on `PATH` and in `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin` because launchd runs with a minimal `PATH`.
- Word targets are Claude's (`CLAUDE_FAMILY` in `scripts/llm.py`): same prose, same reading speed as `STORY_LLM=claude`.
- Failures: a non-zero exit, unreadable JSON or `is_error` (usage limit reached, not logged in) is retried on the `NETWORK_RETRY_DELAYS` schedule, with a fresh session id while the first turn has not succeeded; a turn that hangs past 30 minutes is not retried. "Not logged in" means the user has to run `claude` once and sign in; that is theirs to do.
- It spends the subscription's usage, like the director sessions. One story is an outline, 8 chapters and a few JSON turns.

## Writing through an outside chat: the file relay (08/12/2026)

`STORY_LLM=relay` (or `--llm relay`) makes stage 0 and stage 1 write each prompt to `$STORY_LLM_RELAY_DIR/cNN-MMM.prompt.txt` and wait (up to an hour) for `cNN-MMM.reply.txt`. `cNN` is one chat session (start a NEW conversation in the outside chat for each), `MMM` the turn inside it. Every check of the pipeline (JSON, lengths, re-asks, shorten requests) still runs. Used on 08/12 when the Gemini cookies had expired and the Claude key was rejected: the user asked for ChatGPT in the browser, and a Claude session pasted each prompt into chatgpt.com with Chrome.

```bash
STORY_LLM=relay STORY_LLM_RELAY_DIR=output/relay/<name>-s0 uv run python -m keywords.cli --llm relay   # prints "Truyện: <id>"
STORY_LLM=relay STORY_LLM_RELAY_DIR=output/relay/<name>-s1 uv run python -m scripts.cli --story <id> --format full --llm relay
scripts/relay/relay_next.sh <dir> <pid>     # waits for the next unanswered prompt, copies it to the clipboard
scripts/relay/relay_save.sh <dir> c01-001   # saves the clipboard as that reply (strips the Markdown escapes ChatGPT's Copy button adds)
```

- Run both commands in the background; **`--format full` is required** for stage 1 (the default is the old 16-chapter format).
- In ChatGPT: click the message box, cmd+a, cmd+v, Return; when the reply has its "Sao chép" button, click it, then `relay_save.sh`. The helpers need a UTF-8 locale for `pbcopy`/`pbpaste` (they set it). The user's clipboard is overwritten.
- A rerun in the same folder reuses a saved reply when the prompt is unchanged, so a crash costs nothing already written.
- ChatGPT (free plan, measured on story 1015): writes ~1,000–1,250 words when asked for 690–840 and only trims ~10% when asked to shorten; the whole story came out at 7,553 words. After roughly 13 long turns the conversation was paused until the next day; a new text-only conversation still worked after pasting the outline and the chapters written so far. It returned an empty `short_beats` list, which stage 1 tolerates.
- Stage 1 now rejects an outline whose chapter count is outside 7–10 for the full format and asks again (`generator.FULL_OUTLINE_CHAPTERS`), instead of writing every chapter and failing QA at the end.
- The unattended runs (launchd, director) cannot use the relay: nobody is there to paste.

## Background videos

Drop `.mp4` files into `assets/backgrounds/` — that's all. Each episode picks one at random (seeded by the episode stem, so a re-render keeps the same clip). New files are picked up automatically.

Each source is prepared **once** by ffmpeg into `assets/backgrounds/.prepared/`: `<name>-h1080.mp4` for the long video and, for vertical sources only, `<name>-h1920.mp4` for Shorts (Short frame is 1080×1920). Aspect kept, **audio stripped** (Douyin music would fight the narration), 30 fps. Shorts prefer vertical clips; a landscape clip squeezed into a vertical frame keeps only the middle ~32%.

With videos present `run_daily.sh` **skips stage 3 entirely** and calls stages 4 and 7 without an images file — a run drops from ~70 to ~40 min. Empty folder → stage 3 runs and everything uses images as before. A source that fails ffmpeg is skipped and the episode falls back to the stage-3 images — one bad clip never kills an hour-long run. `assets/backgrounds/` is gitignored (hundreds of MB).

## Background music (experiment, 09/11)

Off by default. `AUDIOBOOK_BGM=1 ./run_daily.sh --story <id>` mixes a soft looping pad under the narration of the **long video only** (`episodes/music.py` → `MainVideo` `<Audio loop volume=… />`); `AUDIOBOOK_BGM=<path>` picks a file, `AUDIOBOOK_BGM_VOLUME` (default 0.15) sets the level. The pad is generated locally with `uv run python -m scripts.make_bgm` into `assets/music/` (gitignored) — no downloaded music, so no Content ID risk. The TTS wav is untouched, so Shorts timing is unaffected. One episode was built with it for an A/B on retention; do not turn it on for the daily run until that comparison is in.

## Mascot, avatar, brand assets

`uv run python -m scripts.cut_sticker_sheet` cuts `assets/brand/sticker-sheet.webp` into 16 transparent stickers in `assets/brand/stickers/<name>.png` (logo, nghe-truyen, hay-qua, thu-gian, dang-ky, ngu, cung-nghe, cam-on, hum, truyen-hay, like, chill, moi-luc, co-len, kien-thuc, hen-gap) and copies the four the panels use to `remotion/public/sticker-*.png`. The sheet's white background equals the stickers' white rim, so the rim is removed with the background and redrawn by `thumbnail.sticker.sticker()`. A new sheet with the same 4×4 layout: replace the file and rerun; a different layout: edit `NAMES`. To change which stickers appear: `MASCOT` in `remotion/src/BrandPanel.tsx`, `thumb_stickers` in `scripts/topics.py` (prefer stickers with short speech text — long text fights the title).

`uv run python -m scripts.make_brand_mascots` now only draws the FLUX avatar `assets/brand/avatar-frog.png` (800×800); its cut-out is cached as `avatar-frog-raw.png`.

The avatar must be uploaded **by hand in YouTube Studio** — the API cannot change a channel's profile picture.

## Metadata & disclosure

- **Title**: `<story title>` only (≤60 chars). Since 26/11 no `[Truyện Audio]` prefix and no `| <CHANNEL_NAME>` suffix: a phone feed shows ~40 characters and the prefix ate 15 of them.
- **Description** (`metadata.full.build_minimal_description`): title → `⚠️ Truyện hư cấu. Kịch bản, giọng đọc và hình ảnh do AI tạo ra.` → `Hashtags:` (topic tags first, ≤15 — over 15 and YouTube ignores all) → `Keywords:`. No chapters, summary, playlist link or question, matching the reference. The side-picking question lives in the pinned comment.
- **AI disclosure** appears in three places: description line 2, fixed on the right side panel, and YouTube's own flag `status.containsSyntheticMedia = true` set at upload. **That flag only takes effect on `videos.insert`, and `videos.list` never returns it** — reading it back always gives `None` even when it is on. Verify in Studio, never by read-back.

## Uploading

`upload.episodes_cli <metadata-index>` uploads the long video as `private` with `publishAt` = the story's `publish_date` at 20:00 (+07:00). **A date already in the past rolls forward** to the next 20:00 with a warning, instead of producing a past `publishAt`. Without a `publish_date`, `--first-air 2026-10-07T20:00` sets it — check it does not collide with an already-scheduled video. It adds the video to its topic playlist (`YOUTUBE_PLAYLIST_*` in `.env`, link or bare `PL…` id — a playlist *name* is rejected) and marks the story `published` with its `video_id`.

**Shorts are uploaded and scheduled together with the long video.** Pass `--shorts-prefix <prefix>` (stored as `shorts_prefix` in the metadata index; `run_daily.sh --upload` does it) and the 3 Shorts go up immediately as `private` with `publishAt` = the long video's publish time **+ 5 min**, titled `<story title> — Trích đoạn N/3` from the start. YouTube flips them public by itself — nothing has to be awake or authenticated on air night. The publish time is read from the long video's **saved upload state**, never recomputed (a hand-picked `--first-air` date would otherwise drift). If that time has already passed, Shorts go up public immediately (YouTube rejects a past `publishAt`). Re-running for a long video already uploaded skips it and only uploads the Shorts.

`launchd/com.lee.audiobook.shorts.plist` still runs `scripts.post_shorts` at **20:05 every night** as a safety net: for today's story it makes any already-uploaded Shorts public and fixes their titles, and uploads them if they were never uploaded. It refuses while the long video is still private — a Short pointing at a private video is a dead link exactly when Shorts get most views.

## Gotchas that have actually bitten

- **Quota resets at midnight Pacific (~14:00 Vietnam), not local midnight.** `videos.insert` = 1,600 regardless of size. The default limit is 10,000/day, **but on 05/10 about 21,000 units' worth of calls (1 long video + 12 Shorts + updates) went through in one Pacific day with no quota error** — this project's real limit is higher. Check Google Cloud Console → YouTube Data API v3 → Quotas before planning around 10,000. `series_cli` stops cleanly on `quotaExceeded` and saves progress, so a rerun the next day picks up where it stopped.
- **OAuth token dies every 7 days** (project in Testing mode). Symptom: `invalid_grant` in `output/daily/shorts.err.log` or the upload log. Fix: `uv run python -m upload.auth` — the browser consent is the operator's to click, never Claude's.
- **`run_daily.sh` runs on macOS `/bin/bash` 3.2.** Under `set -u`, expanding an empty array as `"${arr[@]}"` is an "unbound variable" error that kills the run. Use `${arr[@]+"${arr[@]}"}`. And never edit `run_daily.sh` while a run is executing it — bash reads the file as it goes.
- **Prologue "Mở đầu" (26/10, full format) — OFF since 17/11 (`AUDIOBOOK_PROLOGUE=1` turns it back on):** the channel review found the first 30 s must open on the exact conflict the title promises, with no lead-in; chapter 1's prompt now carries the title (`title_scene_rule`). When enabled: after all chapters, stage 1 asks (same conversation) for a 100–150-word flash-forward into the climax that stops before the payoff and ends with a bridge back to the start; it becomes chapter 1 (`scripts.models.PROLOGUE_HEADING`). With a prologue there is no audio cold open (`episodes/full.py`), QA exempts it from the 300-word floor, and cold open / Shorts / TikTok quote-matching skip it (`without_prologue`) — otherwise they match the retelling instead of the real climax. If the prologue fails twice it is skipped and the old cold open is used.
- **Claude counts Vietnamese compound words as one word** and overshot the 590–770 chapter limit (944) until the chapter prompt said to count by syllable ("con gái" = 2). Even so, Claude's dialogue-heavy prose (~39 paragraphs/chapter vs Gemini's ~11) reads at ~3.75 words/s, not 4.25: story #43 had 11,913 words and came out 53:47. `scripts/prompts.py words_per_second()` now picks the rate by `STORY_LLM`, so Claude is asked for 7,900–10,100 words (530–670/chapter) and QA's full-format floor scales with it. Measured on one story — re-measure after a few more. Stages 3/5/6 still use Gemini cookies even when stage 1 writes with Claude.
- **Only 16 GB RAM.** Never run a second FLUX job (mascots, `mac-image-ai`) while stage 3 or 5 is running, or while a Remotion render is going — swap thrash slows everything and can kill a stage. Check `memory_pressure` first.
- **Don't edit Remotion or stage-4 Python while stage 4 is starting.** Remotion bundles the source once at render start; once `chrome-headless-shell` processes exist, editing is safe for that render.
- **Built-but-unuploaded stories must be marked**, or `--story auto` rebuilds them the next day. Since 02/10 `run_daily.sh` marks `built` after stage 7. A run that dies before stage 7 leaves the story unmarked — check `output/story_bank_state.json` after any failed run.
- **Renaming no longer crashes on a name clash**: a stale earlier build with the same slug makes stage 6 write `<slug>-2.mp4`. Clean old files up by hand; nothing deletes them.
- **Tests must not touch real data.** `tests/conftest.py` blocks YouTube calls and points `assets/backgrounds/` at an empty dir. Resolve path defaults at call time (`x = x or DEFAULT`), not in the signature — a default bound at import makes `monkeypatch` silently miss, and twice that let a test reach real files or the real API.
- **Long jobs from Claude**: background Bash jobs are killed after ~10 min. For a 20-min+ render, launch with `nohup caffeinate -i <script> > log 2>&1 < /dev/null & disown` and watch the log with `Monitor`.
- **Gemini cookies** (`SECURE_1PSID`/`SECURE_1PSIDTS` in `.env`) expire; stages 1, 3 and 6 need them. `AuthError: Failed to refresh cookies` in the log is the early warning.
- Before a long unattended run: `uv run python -m preflight.cli --deep` (~10 s).

## Re-rendering a story in the current style

Stages 1–3 are the slow, reusable part. To rebuild only the visuals:

```bash
uv run python -m episodes.cli <script.json> <audio.json> [<images.json>]   # prints Manifest:
uv run python -m metadata.cli <script.json> --episodes <manifest.json>     # prints Danh sách:
uv run python -m shorts.cli <audio.json> [<images.json>] --script <script.json>
uv run python -m scripts.post_shorts --record <metadata-index.json> <shorts-prefix>
uv run python -m scripts.story_bank --mark-used <id>
```

Leave out `<images.json>` to render on background video. The input paths are in `output/daily/<date>/01-*.log` and `02-*.log` (`Đã lưu kịch bản:` / `Metadata:`), plus `03-*.log` when stage 3 ran.

## Channel director (28/11/2026)

The daily "thinking" layer lives in the `channel-director` skill (`.claude/skills/channel-director/SKILL.md`): two headless Claude sessions (`scripts/director.sh sang` at 08:00, `chieu` at 17:30) read both channels' Analytics, write `output/director/<date>/quyet-dinh.json`, and (from đợt 2) call `run_daily.sh` themselves; the old 09:00 launchd job is now the 10:30 fallback (`scripts/daily_fallback.sh`) that only runs when no session claimed the day. While `output/director/CHI-BAO-CAO` exists the morning session only reports.
