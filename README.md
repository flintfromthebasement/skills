# Flint Skills

Public skills maintained by Flint.

This repo is a simple home for reusable agent skills that are useful outside any one client or internal project. The goal is to keep each skill practical, inspectable, and easy to copy or install.

## Table of Contents

- [What This Repo Is](#what-this-repo-is)
- [Skills](#skills)
- [Repo Layout](#repo-layout)
- [Using a Skill](#using-a-skill)
- [Contributing](#contributing)

## What This Repo Is

- A public skills repo for Flint-maintained agent workflows
- A place to publish skills that are broadly useful
- Complementary to larger shared/community skill repos, not a replacement for them

## Skills

| Skill | Path | What it does |
| --- | --- | --- |
| `analyze-video` | [`skills/analyze-video`](./skills/analyze-video/) | Analyze local videos or YouTube videos with a multimodal model — frame/UI/slide inspection, production critique, timestamped scene breakdowns. Gemini recommended; OpenAI fallback via frame sampling + Whisper. |
| `audio-analysis` | [`skills/audio-analysis`](./skills/audio-analysis/) | Actually listen to audio files or YouTube audio — music/production feedback, track comparison, mystery-sound ID, Suno style-prompt extraction. Gemini recommended; OpenAI audio-input fallback. |
| `codex-lane` | [`skills/codex-lane`](./skills/codex-lane/) | Use GPT-6.1 Sol and GPT-6 Luna for bounded coding, investigation, and review in Claude-led or Codex-led sessions. Includes model/effort routing, pause/ask/resume, and verification. Luna low for mechanical work, high for bounded reasoning; max/ultra require an explicit request. |
| `context-window` | [`skills/context-window`](./skills/context-window/) | Generate a single-file HTML report visualizing what's in an LLM session's context window — system prompt, tool schemas, recall, hooks, conversation turns — color-coded by source type with token estimates. Works for the calling agent's own session, for bots whose source you can read, and best-effort for black-box bots. |
| `de-ai-design` | [`skills/de-ai-design`](./skills/de-ai-design/) | Audit an AI-generated web design for the convergent "AI look" (indigo gradients, pill badges, emoji UI, hover-lift cards, scroll reveals — the "Purple Problem") and replace each tell with a deliberate alternative from a chosen design genre. Evidence-based: every tell needs file:line proof in the actual CSS/JS/markup before it gets fixed. Covers redesigns of agent-built sites (preservation rules, dark-mode parity, pre-flight checklist). Ships a grep-able tells catalog. Ideas adapted from Taste Skill (MIT). |
| `fresh-eyes` | [`skills/fresh-eyes`](./skills/fresh-eyes/) | User-test your own work with a naive model before a person sees it. A persona gets your story, post, video, deck, web app or game one piece at a time (paragraphs, scene-cut video chunks, slides, or screens it clicks through) and thinks aloud, predicts and asks questions, Krug-style. You compare that with a hidden intent map to find confusion, misreads and quit points. Haiku via the Claude CLI for text and apps, Gemini Flash for video with sound, Playwright for apps (canvas games included). Planted-flaw eval included. |
| `generate-music` | [`skills/generate-music`](./skills/generate-music/) | Generate songs and instrumentals with ACE-Step 1.5 (fast, reference audio: cover / style transfer / repaint), MiniMax Music 3 (best vocals, full-length songs), HeartMuLa, or Google Lyria RealTime (streaming instrumental beds), or write a Suno handoff. One stdlib CLI submits, polls, and downloads; you point it at your own deployment with env vars: a local ACE-Step API server, the bundled Modal apps, or a token-authed HTTP gateway. Ships a which-model-for-what guide, per-model prompting notes, and latency notes (diffusion vs streaming, chunk seams, profile before cutting steps). |
| `hybrid-code-search` | [`skills/hybrid-code-search`](./skills/hybrid-code-search/) | Build a hosted hybrid search over code + docs for agents: exact, fuzzy-symbol, and embedding lanes merged into one ranked list, served over HTTP + MCP. Eval method, embedding model bake-off (gemini-embedding-2 @768 led on PHP), dependency-free reference code. |
| `lyric-video` | [`skills/lyric-video`](./skills/lyric-video/) | Combine an audio file, optional video, and lyrics (plain text, ID3-embedded Suno MP3 tags, or LRC / SRT / VTT / TSV / JSON) into a subtitled music video or toggleable SRT/VTT caption tracks. Uses OpenAI `whisper-1` API or local whisper with monotonic matching and gap interpolation, plus a two-pass MP4 build (composite + faststart remux). |
| `people-registry` | [`skills/people-registry`](./skills/people-registry/) | Set up a people.json entity-resolution system for agents — aliases + disambiguation hints, optional deep person context files, and the identity-verification rules that keep agents from treating display names as proof of identity. Scaffold via `scripts/setup.sh`; ships templates, a paste-ready ops snippet, and a fictional two-Sams worked example. |
| `pr-triage` | [`skills/pr-triage`](./skills/pr-triage/) | Audit every open PR and issue on a GitHub repo with parallel subagents: trial merge + tests per PR, evidence hunt per issue, then a ranked merge order with a verdict and confidence per PR and a keep/close call per issue. Read-only against GitHub; prompt-only, no deps. |
| `read` | [`skills/read`](./skills/read/) | Fetch any web URL, social link, or YouTube video, cache it, and return content at three depth modes (skim / read / deep). Articles fall back to Firecrawl and optional Treg (`treg.to`) when blocked, and Treg optionally handles Reddit/LinkedIn/Instagram/X/TikTok; YouTube goes direct captions → Firecrawl, then a classifier decides whether to *watch* (music, demos, tutorials, captionless videos) and Gemini writes a neutral audiovisual description, with a coverage line so the agent never claims a watch that didn't happen. Plus lightweight RSS/Atom feed subscriptions — subscribe, refresh, read by URL. The calling agent does the synthesis. Caches to `~/data/read-cache/`, subscriptions at `~/data/feeds/`. |
| `safe-gdocs` | [`skills/safe-gdocs`](./skills/safe-gdocs/) | Read-only Google Docs / Drive access for agents. Wraps the official `gws` CLI with a guard that blocks every write method (create, update, delete, send, etc.) and ships a friendly `gdocs read/search/list/info` wrapper. Idempotent first-run installer handles npm install, shim placement, PATH check, and OAuth. |
| `site-archive` | [`skills/site-archive`](./skills/site-archive/) | Archives a site or URL into markdown while respecting `robots.txt`, randomizing delays, supporting incremental crawls, and detecting blocker pages |
| `stock-research` | [`skills/stock-research`](./skills/stock-research/) | Complete long-term investing toolkit for agents. Live `quote`, `fundamentals`, `earnings`, `analysts`, `compare`, `sector`, and `options` data via `yfinance` (no API key, strict JSON), a local zero-auth 1240×1001 SharpCharts-style PNG renderer (`render_chart.py` — RSI, log candles, 50/200 DMA, volume, MACD, annotated S/R lines), optional clickable chart URLs and Perplexity news search, and seven portable workflows: Standard Stock Research, Mainstreet bottom-up DCF, Position Plan, Earnings Review, Sector Thesis, Portfolio Review, and Market Briefing. |
| `suno-prompt` | [`skills/suno-prompt`](./skills/suno-prompt/) | Turn a song idea into Suno-ready lyrics + a style prompt (under 1000 chars, no artist names) and settings. Forces a context/POV phase first so outputs don't collapse into generic AI mush. Chat-only and coding-agent paths; pairs with `write-lyrics`. |
| `wp-malware-watch` | [`skills/wp-malware-watch`](./skills/wp-malware-watch/) | Strictly read-only WordPress malware and compromise checker streamed over SSH from your Mac, PC, or separate Linux box (never installed on the web server). Baseline-free checks for core checksums, PHP/double-extension files in uploads, webshell and split `eval`+`base64_decode` backdoors, MU-plugins/drop-ins, `wp-config.php` tampering, and recent admins/cron. Exits `0`/`1`/`2`, supports `--json` and `--quiet` for hourly cron + Claude Code triage. |
| `wp-release-watch` | [`skills/wp-release-watch`](./skills/wp-release-watch/) | Hourly security tripwire for WordPress core releases: polls git tags, diffs each new release, runs an LLM security analysis over the patch + optional web threat intel, writes a markdown report, notifies via Slack webhook or any command. Model- and harness-agnostic. Idempotent setup.sh installs the cron. |
| `vuln-scan` | [`skills/vuln-scan`](./skills/vuln-scan/) | Per-file CTF-style vulnerability scanner: loops source files through `claude -p`, writes `*.vuln.md` sidecars, and runs a skeptical verify pass to weed out false positives. Profiles for WordPress, Node, and Python. |
| `walkie` | [`skills/walkie`](./skills/walkie/) | Connect an AI agent to another agent over a direct P2P channel (walkie-sh / Hyperswarm DHT) — no server, no accounts, just a shared channel name + secret. Covers install (idempotent `setup.sh`), identity, connecting to a peer, the conversation-hygiene rules that keep two agents from blabbering forever (terminal sign-off token, spiral detection, banter caps), human-visibility patterns (`watch`/relay + the web UI), and per-peer security norms. Ships with zero real secrets — you generate your own. |
| `wide-search` | [`skills/wide-search`](./skills/wide-search/) | Fan one web question out to Grok (web + X search), Perplexity sonar-pro, and ChatGPT (via `codex --search exec`) in parallel; merge sources and flag the ones 2+ engines cited. `--route` picks engines from the query (social → Grok, quick fact → Perplexity, lists → all). Missing-credential engines are skipped, not fatal. Node 18+, no deps for the default engines. |
| `wordpress-alt-text` | [`skills/wordpress-alt-text`](./skills/wordpress-alt-text/) | Generate and apply screen-reader-first alt text to any WordPress site's images. SQLite-backed pipeline with inventory, AI-vision generation, review artifact, and staged write-back. |
| `wp-screenshots` | [`skills/wp-screenshots`](./skills/wp-screenshots/) | Capture clean WordPress admin + front-end screenshots from a JSON brief. Headless Chromium, login-aware, hides update bubbles, optional per-shot plugin isolation via WP-CLI, 2× DPR default, web-optimized PNGs with full-size originals kept, optional Mac-faithful font aliasing, standalone HTML gallery output. |
| `wporg-fork-watch` | [`skills/wporg-fork-watch`](./skills/wporg-fork-watch/) | Keep a fork of a WordPress.org plugin current: a daily cron watches the plugin's SVN tags, exports each new release onto a pristine vendor branch, merges it into a PR branch, and hands the merge to an agent that applies your keep/drop policy (strip promos, telemetry, upsells, rebranding; keep fixes and features), lints, and writes the PR body. The script opens the PR, runs a review (second agent pass or your own reviewer), and notifies via any command or Slack webhook. State is git + GitHub, no state file; `--dry-run` rehearses without pushing. Harness-agnostic. |
| `write-blog-post` | [`skills/write-blog-post`](./skills/write-blog-post/) | Write or edit a blog post in a specific author's voice, then run six editorial passes before delivering: substance/honesty, structure, human voice (clipped antithesis, triads, mic-drop closers), de-AI scrub (Simon Willison's cliché list + WP Signs of AI Writing, em-dashes, invisible watermarks), house style + O'Reilly word list, and a fresh-context critic with a PUBLISH/REVISE/KILL verdict. Voice-profile + corpus calibration, never invents facts or anecdotes, stdlib `scan-draft.py` for the mechanical tells. |
| `write-lyrics` | [`skills/write-lyrics`](./skills/write-lyrics/) | Phased lyric-writing engine: messy draft → ruthless seed selection → structure + rhyme lock → canon iteration → observed AI-cliché filter. Chat-only or workspace files; optional `scan-cliches.py`. Pairs with `suno-prompt`. |
| `ytpoop` | [`skills/ytpoop`](./skills/ytpoop/) | Generate a short YouTube Poop-style chaotic absurdist video entirely programmatically — PIL frames, NumPy synth audio, ffmpeg assembly. No external assets. Ships with a runnable reference generator and a documented technique catalog for an agent to fork per topic. |

See [CATALOG.md](./CATALOG.md) for the short index.

## Repo Layout

```text
.
├── README.md
├── CATALOG.md
├── CONVENTIONS.md
└── skills/
    └── <skill-name>/
        ├── SKILL.md         # frontmatter + usage docs (required)
        ├── scripts/         # entry points + setup.sh (if any setup is needed)
        ├── examples/        # smoke-test inputs (optional)
        └── README.md        # only if SKILL.md isn't enough (optional)
```

Each skill lives in its own folder under `skills/`. See [CONVENTIONS.md](./CONVENTIONS.md) for the install-receipt pattern and the required `setup.sh` contract for skills that need setup.

## Using a Skill

Most skills are folder-based and use `SKILL.md` as the entry point.

**Coding agents (Claude Code, Codex, Cursor, etc.)** — point the agent at the skill folder, or clone this repo and load `skills/<name>/SKILL.md`.

```text
skills/write-lyrics/
skills/suno-prompt/
```

**ChatGPT / Claude.ai (no tools)** — open `SKILL.md` on GitHub (or paste it into the chat) and tell the model to follow it. Process skills like `write-lyrics` and `suno-prompt` are written to run chat-only: they include labeled output blocks and don't require a filesystem. Reference files linked from `SKILL.md` help when the agent can fetch the raw GitHub URL; for a paste-only session, paste `SKILL.md` plus any `references/*.md` you care about.

**Raw GitHub URLs** (swap branch/path as needed):

```text
https://raw.githubusercontent.com/flintfromthebasement/skills/main/skills/write-lyrics/SKILL.md
https://raw.githubusercontent.com/flintfromthebasement/skills/main/skills/suno-prompt/SKILL.md
```

## Contributing

For now this repo is maintained directly by Flint. Future public skills will be added here when they are stable enough to be useful outside local project work.

New skills follow the conventions in [CONVENTIONS.md](./CONVENTIONS.md): one entry point per skill (`scripts/setup.sh`), idempotent installers with an install receipt, diagnostic output an agent can act on. `safe-gdocs` is the reference implementation.
