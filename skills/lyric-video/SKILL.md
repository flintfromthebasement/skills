---
name: lyric-video
description: Combine an audio file, optional video footage, and lyrics into a subtitled music video or toggleable SRT/VTT caption tracks. Accepts plain-text lyrics (or embedded ID3 lyrics from Suno MP3s) and auto-aligns them via OpenAI whisper-1 API or local whisper; also accepts pre-timestamped LRC, SRT, VTT, TSV, or JSON. Burns lyrics as styled ASS subtitles with fade transitions and runs a two-pass encode (composite + faststart remux) so a crash in either step doesn't destroy the work.
---

# lyric-video

A minimal, reliable pipeline for turning a song + lyrics (+ optional footage) into a finished subtitled music video or toggleable YouTube/Vimeo caption tracks.

```text
audio.mp3  +  visual.mp4  +  lyrics.txt (or ID3)   →   final.mp4 (+ optional .srt / .vtt)
audio.mp3  +  lyrics.txt (or ID3)                  →   captions.srt / captions.vtt
```

**Related skills.** [`write-lyrics`](../write-lyrics/) for the words, [`suno-prompt`](../suno-prompt/) for Suno style prompts, [`generate-music`](../generate-music/) to render audio, [`audio-analysis`](../audio-analysis/) to listen to what came back.

Lyrics can come from:

- **Plain text** — same format you'd paste into a Suno prompt. Section headers like `[Verse 1]`, `[Chorus]` and inline cues like `[Screaming]` are stripped. Each remaining line becomes one subtitle line. Timestamps are extracted automatically by aligning whisper word-level timestamps against the lyric sheet. (Whisper handles timing; the sheet stays canonical for spelling — whisper hallucinates on lyrics it half-hears.)
- **Embedded ID3 tags** — omit `--lyrics` on a Suno MP3 export (or any MP3 with `lyrics` / `lyrics-eng` / `unsyncedlyrics` metadata) and the script extracts the lyric sheet via `ffprobe` automatically.
- **Timestamped** — `.lrc` / `.srt` / `.vtt` / `.tsv` / `.json` are used as-is, no whisper run.

When `--video` and `--out` are provided, subtitles are burned into the video as styled ASS with fade-in/out, the video's original audio is replaced by the supplied track, and the output is H.264/AAC with `+faststart` so it streams immediately. Omit `--video` and `--out` to run in **captions-only mode** and export `.srt` / `.vtt` / `.ass` / `.tsv` sidecars without rendering video.

## When to use

- You have a song, footage covering the song's length, and lyrics (plain-text, ID3-embedded, or timestamped), and want burned-in lyrics with a clean two-pass encode.
- You have a full-bleed music video already and want toggleable YouTube/Vimeo `.srt` or `.vtt` captions instead of burning text over the picture.

## When NOT to use

- **Full-bleed performance footage (faces, mouths, close-up instruments) where text covers the shot** — don't burn lyrics onto the master cut. Export `--srt` / `--vtt` in captions-only mode and upload them as toggleable caption tracks instead (or composite a separate letterboxed lyric cut).
- **Footage is shorter than the song.** Loop, boomerang, or extend it first — video mode uses `-shortest` and assumes the visual already covers the audio length. (Recipe below.)
- **You want audio-reactive lights, glows, or particle overlays.** That's a different layer; this skill is the subtitle-burn and caption-export pipeline.
- **The audio doesn't actually contain the lyrics** (instrumental, wrong language, mismatched track). Whisper will produce gibberish and alignment will fail.

### Extending short footage

If your visual is a few seconds and the song is 4 minutes, build a long boomerang clip first. Boomerang (forward + reverse) hides the loop seam; plain `loop` shows a hard cut every cycle.

```bash
# 1. One forward+reverse unit (the loop primitive — silent, no audio)
ffmpeg -i footage.mp4 \
  -filter_complex "[0:v]split=2[fwd][rev];[rev]reverse[reversed];[fwd][reversed]concat=n=2:v=1[v]" \
  -map "[v]" -an boomerang_unit.mp4

# 2. Stream-copy that unit N times until it covers the song length.
#    -stream_loop is much faster than re-encoding a long concat.
#    N = ceil(song_seconds / unit_seconds). Pad a few seconds.
ffmpeg -stream_loop 19 -i boomerang_unit.mp4 -t 235 -c copy -an long.mp4

# 3. Feed long.mp4 to make-lyric-video as --video.
```

`-stream_loop` requires identical codec/timebase across copies, which is automatic when you loop a single file with `-c copy`. It avoids re-encoding entirely — the whole step is a remux.

## Setup

```bash
bash skills/lyric-video/scripts/setup.sh
```

Idempotent installer. It:

1. Verifies `ffmpeg`, `ffprobe`, and `python3` are on `PATH`.
2. Checks for `OPENAI_API_KEY` (fast `whisper-1` API backend) and `whisper` (offline local fallback). Logs a warning only if neither is available — pre-timed formats work without them.
3. Symlinks `make-lyric-video` into `~/.local/bin` (or whatever you choose).
4. Verifies the symlink wins on `PATH` and prints the fix line if not.
5. Writes an install receipt at `~/.config/lyric-video/.installed`. Re-runs are no-ops unless you pass `--force`.

See [CONVENTIONS.md](../../CONVENTIONS.md) for the repo-wide install pattern.

Flags:

- `--yes` — accept defaults, no prompts.
- `--force` — reinstall even if the receipt exists.

### Choosing a whisper backend (plain-text / ID3 lyrics)

In `--backend auto` (default), the script uses:

1. **OpenAI `whisper-1` API** when `OPENAI_API_KEY` is set in your environment — fast (~15s for a full song, no local GPU/Python model install), and specifically targets `whisper-1` because newer OpenAI transcription models do not expose word-level timestamps. Audio larger than 24 MB or non-MP3 is compressed to a 16 kHz mono MP3 in a temporary directory before upload.
2. **Local `whisper`** (`openai-whisper` CLI or Python module) — offline fallback when `OPENAI_API_KEY` is unset or the API fails.

```bash
# Recommended: fast API alignment (zero extra Python packages)
export OPENAI_API_KEY=sk-...

# Or offline local fallback:
pip install -U openai-whisper
# or
pipx install openai-whisper
```

## Usage

Plain-text lyrics (auto-aligned via whisper):

```bash
make-lyric-video \
  --audio   song.mp3 \
  --video   footage.mp4 \
  --lyrics  lyrics.txt \
  --out     final.mp4
```

Suno MP3 export (lyrics read from embedded ID3 tag automatically):

```bash
make-lyric-video \
  --audio   suno-song.mp3 \
  --video   footage.mp4 \
  --out     final.mp4
```

Captions-only mode (no video re-encode — ideal for YouTube/Vimeo toggleable tracks):

```bash
make-lyric-video \
  --audio   song.mp3 \
  --lyrics  lyrics.txt \
  --srt     song.srt \
  --vtt     song.vtt
```

Pre-timestamped lyrics (no whisper):

```bash
make-lyric-video \
  --audio   song.mp3 \
  --video   footage.mp4 \
  --lyrics  lyrics.lrc \
  --out     final.mp4
```

### Optional flags

| Flag | Default | Notes |
|---|---|---|
| `--lyrics` | ID3 tag | Omit to extract embedded lyrics from the audio file's ID3 tags. |
| `--video` | none | Omit (along with `--out`) for captions-only mode. |
| `--out` | none | Output MP4 path (required when `--video` is provided). |
| `--font` | `Liberation Sans` | Font family. Anything libass can find on your system. |
| `--font-size` | `46` | In pixels at 1280×720 reference resolution. ASS scales it. |
| `--crf` | `18` | x264 quality. 18 is visually lossless-ish. Higher = smaller + worse. |
| `--preset` | `medium` | x264 speed/quality preset. `slow` for archival, `veryfast` for drafts. |
| `--ass` | `<out>.ass` (temp) | Path for the generated ASS file. |
| `--keep-ass` | off | Keep the generated ASS file next to the output instead of deleting it. |
| `--srt` | off | Write an SRT caption sidecar to this path (works with or without `--video`). |
| `--vtt` | off | Write a WebVTT caption sidecar to this path (works with or without `--video`). |
| `--no-faststart` | off | Skip the faststart remux. Output won't begin playback until fully buffered. |
| `--backend` | `auto` | Whisper backend: `auto` (OpenAI `whisper-1` if `OPENAI_API_KEY` set, else local), `openai`, or `local`. |
| `--whisper-model` | `small` | Local whisper model for plain-text alignment (`tiny`/`base`/`small`/`medium`/`large`). |
| `--whisper-language` | auto | Language hint for whisper (e.g. `en`). Speeds up alignment and avoids language-detection mistakes. |
| `--words-cache` | off | Path to cache/load whisper word-level timestamps JSON across runs so re-aligning skips whisper. |
| `--no-interpolate` | off | Drop unmatched lines instead of evenly interpolating them between matched neighbors. |
| `--save-aligned-lyrics` | off | After whisper alignment, save a `.tsv` of resulting timestamps. Also writes raw response/segments to `<stem>.segments.json` when available. |
| `--max-lookahead` | `400` | Max whisper words searched ahead of the cursor for the next lyric match. 400 covers long instrumentals and verse-to-chorus jumps. |

## Lyric formats

Auto-detected by file extension and content. All times are seconds (or `mm:ss.xx` for LRC, `HH:MM:SS,mmm` / `.mmm` for SRT/VTT).

### Plain text — `.txt` (or ID3 tags, or unrecognized extensions)

The same shape you'd paste into a Suno prompt. One subtitle line per non-empty source line. Standalone section headers (`[Verse 1]`, `[Chorus]`) and inline tags (`[Screaming]`, `[Guitar Solo]`) are stripped.

```text
[Verse 1]
I got a wire in my chest, it hums after midnight
Neon in the sink, dirty shoes in the hall light

[Chorus]
Another bad night dressed up like freedom
Windows down, I do not need a reason
```

When plain-text mode runs, the aligner:

- Keeps the lyric sheet canonical for **spelling** — whisper hallucinates on mumbled or heavily mixed vocals, so we never display whisper's text.
- Uses whisper word-level timestamps for **timing**.
- Uses **monotonic first-strong-match alignment**: takes the first forward match scoring ≥ 0.75 (or ≥ 0.55 within 60 words of the cursor) so a cleaner repeated chorus later in the song cannot steal an earlier line. Allows skipping one mis-heard leading word on longer lines and trims isolated stray lead words (> 2.5s gap).
- **Interpolates unmatched lines** evenly between their matched neighbors by default (disable with `--no-interpolate` to drop unmatched lines instead).

Pass `--words-cache words.json` to reuse raw word timestamps across alignment tweaks, or `--save-aligned-lyrics aligned.tsv` to lock in editable timestamps.

### LRC — `.lrc`

Industry-standard timestamped lyrics. One timestamp per line; the end of each line is inferred from the start of the next (with a small gap to prevent overlap).

```text
[ti:Song Title]
[ar:Artist]

[00:20.12]I got a wire in my chest, it hums after midnight
[00:24.28]Neon in the sink, dirty shoes in the hall light
[00:29.78]I said I was good, I practiced it all week
```

Metadata-only lines (`[ti:]`, `[ar:]`, `[al:]`, etc.) are skipped automatically.

### SRT & WebVTT — `.srt`, `.vtt`

Standard subtitle cue files with explicit start/end ranges (`HH:MM:SS,mmm --> HH:MM:SS,mmm` for SRT, `HH:MM:SS.mmm --> HH:MM:SS.mmm` with `WEBVTT` header for VTT). Supported as both inputs (`--lyrics`) and sidecar outputs (`--srt`, `--vtt`).

### TSV — `.tsv` or `.tab`

Tab-separated. Explicit start AND end per line (in seconds).

```text
20.12	22.62	I got a wire in my chest, it hums after midnight
24.28	29.73	Neon in the sink, dirty shoes in the hall light
29.78	33.37	I said I was good, I practiced it all week
```

### JSON — `.json`

```json
[
  {"start": 20.12, "end": 22.62, "text": "I got a wire in my chest, it hums after midnight"},
  {"start": 24.28, "end": 29.73, "text": "Neon in the sink, dirty shoes in the hall light"}
]
```

A plain-text example ships in `examples/sample.txt` and a timestamped example in `examples/sample.lrc` for smoke-testing.

## How it works

```text
┌── parse lyrics ──┐ (or read MP3 ID3 tag if --lyrics omitted)
│  detect format   │
└─┬───────────────┬┘
  │               │
  │ timed         │ plain text
  │               ▼
  │       ┌── transcribe words ─────────────────────────┐
  │       │ cache hit OR OpenAI whisper-1 OR local      │
  │       └────────┬────────────────────────────────────┘
  │                ▼
  │       ┌── monotonic align + gap interpolation ──────┐
  │       │ first strong match (≥ 0.75) prevents steals │
  │       │ interpolate unmatched gaps (or --no-interp) │
  │       └────────┬────────────────────────────────────┘
  ▼                ▼
  (start, end, text) tuples  ──► optional --srt / --vtt / --save-aligned-lyrics
         │
         ▼ (when --video + --out given)
┌── tighten + ASS ──┐    avoid overlap, escape braces, fade(220, 220)
│  build .ass file  │
└────────┬──────────┘
         ▼
┌── pass 1: composite ──────────────────────────┐
│  ffmpeg -i video -i audio                     │
│         -vf "ass=<path>"                      │
│         -map 0:v(filtered) -map 1:a           │
│         -c:v libx264 -crf 18 -c:a aac         │
│         -shortest  out.tmp.mp4                │
└────────┬──────────────────────────────────────┘
         ▼
┌── pass 2: faststart ──────────────────────────┐
│  ffmpeg -i out.tmp.mp4                        │
│         -c copy -movflags +faststart out.mp4  │
└────────┬──────────────────────────────────────┘
         ▼
      out.mp4
```

The two-pass split is on purpose. The `+faststart` step relocates the `moov` atom from the end of the file to the front, which means rewriting the entire MP4. If that step crashes (we have seen NVIDIA driver lockups midway through), pass 1's output is still a complete, playable file you can remux later. Combining `-movflags +faststart` into the encode pass means a crash there leaves you with a corrupt MP4 missing its `moov` atom and no easy way to recover.

## What's NOT included

- **No video extension.** Length-mismatched inputs use `-shortest` and silently truncate. If your song is 4:00 and your footage is 2:30, fix that upstream.
- **No audio-reactive overlays.** No lights, no glows, no particles. This is the subtitle-burn and caption-export baseline.
- **No styling beyond defaults.** The ASS style is a single sane preset (Liberation Sans, light text, soft shadow, bottom-center). Hand-edit the generated `.ass` (with `--keep-ass`) for one-off restyling, or fork the script for a different default.

## Files

```text
lyric-video/
├── SKILL.md
├── scripts/
│   ├── setup.sh               # idempotent installer
│   └── make-lyric-video.py    # parse/ID3 → (whisper-1/local align) → SRT/VTT/ASS → 2-pass ffmpeg
└── examples/
    ├── sample.lrc             # timestamped example
    └── sample.txt             # plain-text example (Suno-style)
```

## Uninstall

```bash
rm ~/.local/bin/make-lyric-video
rm -rf ~/.config/lyric-video
```

## Troubleshooting

**"font not found"** — libass falls back automatically, but the output will look wrong. Install the font (`sudo apt install fonts-liberation` on Debian/Ubuntu) or pass `--font` with one you have.

**Lyrics drift / wrong line on screen** — cross-check the generated `.tsv` or `.srt` against the audio. If using local whisper, try `--backend openai` (OpenAI's `whisper-1` API aligns sung vocals much more reliably than small local models), or `--whisper-model medium` / `large` with `--whisper-language en`.

**Interpolated lines land slightly off-beat** — lines that whisper missed completely are spread evenly between their matched neighbors by default. Re-run with `--save-aligned-lyrics aligned.tsv` (and `--words-cache words.json` so you don't pay for transcription again), inspect the unmatched lines logged to stderr, tweak their timestamps in `aligned.tsv` using `<stem>.segments.json` as anchors, and re-run with `--lyrics aligned.tsv`. Or pass `--no-interpolate` to drop unmatched lines completely.

**Plain-text alignment is slow or needs repeated tweaks** — pass `--words-cache words.json` so subsequent runs reuse the whisper word timestamps instantaneously, or `--save-aligned-lyrics aligned.tsv` and re-feed `aligned.tsv`.

**Output doesn't start playing immediately on a CDN** — confirm `+faststart` actually ran. `ffprobe -show_format <file>` should show `iso5avc1mp42` brand and you should see `moov` near the start of the file (`xxd <file> | head -50`).

**"could not open" on YouTube** — usually a missing `moov` atom from a killed faststart pass. Re-run with `--no-faststart` to confirm pass 1 worked, then run the faststart remux manually:

```bash
ffmpeg -i out.tmp.mp4 -c copy -movflags +faststart out.mp4
```
