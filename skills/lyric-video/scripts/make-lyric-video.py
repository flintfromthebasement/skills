#!/usr/bin/env python3
"""make-lyric-video — combine audio + video + lyrics into a subtitled music video (or SRT/VTT captions).

Two-pass build (when rendering video):
  1. Composite (ffmpeg burns ASS into the picture, swaps in the supplied audio).
  2. Faststart remux (relocates moov atom to the front for streaming).

Splitting the passes means a crash in step 2 leaves step 1's output intact and
recoverable, instead of a corrupt MP4 with a missing moov atom.

Usage:
  make-lyric-video --audio song.mp3 --video footage.mp4 --lyrics lyrics.txt --out final.mp4
  make-lyric-video --audio song.mp3 --srt song.srt --vtt song.vtt

Lyric formats (auto-detected):
  - .lrc / .srt / .vtt / .tsv / .json   timestamped, used as-is
  - .txt or anything else               plain text — runs whisper to align against the audio,
                                        using the lyric sheet as the canonical word source
                                        (whisper handles timing, the sheet handles spelling)
  - omitted --lyrics                    reads embedded ID3 lyrics from the audio file (e.g. Suno MP3s)

Plain-text alignment supports OpenAI `whisper-1` API (needs OPENAI_API_KEY) and local `whisper`.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

GAP = 0.05
MIN_LINE_LEN = 0.6

OPENAI_API_URL = "https://api.openai.com/v1/audio/transcriptions"
OPENAI_MODEL = "whisper-1"  # only OpenAI transcription model exposing word-level timestamps
MAX_UPLOAD_MB = 24

# Section headers and inline stage directions in Suno-style lyric prompts.
SECTION_HEADER_RE = re.compile(r"^\s*\[[^\]]*\]\s*$")
INLINE_TAG_RE = re.compile(r"\[[^\]]*\]")
TIMESTAMP_LINE_RE = re.compile(r"\[\d+:\d+(?:\.\d+)?\]")
CUE_ARROW_RE = re.compile(
    r"^\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)

ASS_HEADER_TMPL = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
ScaledBorderAndShadow: yes
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,{font},{font_size},&H00F0EBE0,&H00FFFFFF,&H80000000,&HC0000000,1,0,0,0,100,100,0,0,1,2.4,3.0,2,80,80,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


# --------------------------------------------------------------------------- #
# Media probing & ID3 extraction
# --------------------------------------------------------------------------- #

def ffprobe_duration(path):
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and res.stdout.strip():
        try:
            return float(res.stdout.strip())
        except ValueError:
            pass
    return 600.0


def lyrics_from_id3(audio_path):
    """Extract embedded lyrics from audio container/ID3 tags (e.g. Suno MP3 exports)."""
    for key in ("lyrics-eng", "lyrics", "LYRICS", "unsyncedlyrics"):
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", f"format_tags={key}",
                "-of", "default=nw=1:nk=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout
    return ""


# --------------------------------------------------------------------------- #
# Lyric parsing
# --------------------------------------------------------------------------- #

def parse_lrc(path):
    pat = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)")
    raw = []
    with open(path, "r", encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            m = pat.match(ln)
            if not m:
                continue
            mins, secs, text = m.groups()
            t = int(mins) * 60 + float(secs)
            text = text.strip()
            if text:
                raw.append((t, text))
    raw.sort(key=lambda r: r[0])
    out = []
    for i, (start, text) in enumerate(raw):
        end = raw[i + 1][0] - GAP if i + 1 < len(raw) else start + 5.0
        out.append((start, max(end, start + MIN_LINE_LEN), text))
    return out


def parse_tsv(path):
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if not ln or ln.startswith("#"):
                continue
            parts = ln.split("\t")
            if len(parts) < 3:
                continue
            try:
                start = float(parts[0])
                end = float(parts[1])
            except ValueError:
                continue
            text = "\t".join(parts[2:]).strip()
            if text:
                out.append((start, end, text))
    return out


def parse_json(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        sys.exit(f"{path}: expected a JSON array of {{start, end, text}} objects")
    return [(float(d["start"]), float(d["end"]), str(d["text"])) for d in data]


def _cue_ts(h, m, s, ms):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _parse_cue_subtitles(path):
    """Parse SRT or WebVTT subtitle cues into (start, end, text) tuples."""
    content = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\s*\r?\n", content.strip())
    out = []
    for block in blocks:
        lines = [ln.rstrip("\r") for ln in block.splitlines()]
        if not lines:
            continue
        head = lines[0].strip()
        if head.startswith("WEBVTT") or head.startswith("NOTE") or head.startswith("STYLE") or head.startswith("REGION"):
            continue
        arrow_idx = None
        for idx, ln in enumerate(lines[:2]):
            if "-->" in ln and CUE_ARROW_RE.match(ln):
                arrow_idx = idx
                break
        if arrow_idx is None:
            continue
        m = CUE_ARROW_RE.match(lines[arrow_idx])
        start = _cue_ts(*m.groups()[:4])
        end = _cue_ts(*m.groups()[4:])
        text_lines = [ln.strip() for ln in lines[arrow_idx + 1:] if ln.strip()]
        text = "\n".join(text_lines)
        if text:
            out.append((start, max(end, start + MIN_LINE_LEN), text))
    return out


def parse_srt(path):
    return _parse_cue_subtitles(path)


def parse_vtt(path):
    return _parse_cue_subtitles(path)


def parse_plain_text(text):
    """Parse plain-text lyrics, stripping [Section] headers and inline [cue] tags."""
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if SECTION_HEADER_RE.match(s):
            continue  # [Verse 1], [Chorus], [Bridge], etc.
        s = INLINE_TAG_RE.sub("", s)
        s = re.sub(r"\s{2,}", " ", s).strip()
        if s:
            lines.append(s)
    return lines


def parse_plain(path):
    return parse_plain_text(Path(path).read_text(encoding="utf-8"))


def detect_format(path):
    """Return one of: 'lrc', 'tsv', 'json', 'srt', 'vtt', 'plain' based on extension + content sniff."""
    ext = path.suffix.lower()
    if ext == ".lrc":
        return "lrc"
    if ext in (".tsv", ".tab"):
        return "tsv"
    if ext == ".json":
        return "json"
    if ext == ".srt":
        return "srt"
    if ext == ".vtt":
        return "vtt"
    if ext == ".txt":
        return "plain"

    with open(path, "r", encoding="utf-8-sig") as f:
        for ln in f:
            s = ln.strip()
            if not s:
                continue
            if s.startswith("WEBVTT"):
                return "vtt"
            if CUE_ARROW_RE.match(s):
                return "vtt" if "." in s.split("-->", 1)[0] and "," not in s.split("-->", 1)[0] else "srt"
            if TIMESTAMP_LINE_RE.search(s):
                return "lrc"
            if s.startswith("{") or (s.startswith("[") and (s == "[" or "{" in s or '"' in s)):
                return "json"
            if SECTION_HEADER_RE.match(s):
                continue
            if "\t" in s:
                parts = s.split("\t")
                try:
                    float(parts[0])
                    float(parts[1])
                    return "tsv"
                except (IndexError, ValueError):
                    pass
            if s.isdigit():
                continue  # possible SRT cue index before timestamp line
            return "plain"
    return "plain"


def parse_lyrics(path):
    """Return ('timed', [(start, end, text), ...]) or ('plain', [text, text, ...])."""
    fmt = detect_format(path)
    if fmt == "lrc":
        return "timed", parse_lrc(path)
    if fmt == "tsv":
        return "timed", parse_tsv(path)
    if fmt == "json":
        return "timed", parse_json(path)
    if fmt == "srt":
        return "timed", parse_srt(path)
    if fmt == "vtt":
        return "timed", parse_vtt(path)
    return "plain", parse_plain(path)


# --------------------------------------------------------------------------- #
# Whisper word transcription & alignment
# --------------------------------------------------------------------------- #

WORD_NORM_RE = re.compile(r"[^a-z0-9']+")


def normalize_word(w):
    return WORD_NORM_RE.sub("", w.lower()).strip("'")


def tokenize_line(line):
    return [t for t in (normalize_word(w) for w in line.split()) if t]


def _starts(tok, stream_tok):
    return stream_tok == tok or (len(tok) > 3 and stream_tok.startswith(tok[:4]))


def _compress_audio_mp3(audio_path, out_mp3):
    """Compress audio to 16kHz mono 64kbps MP3 for OpenAI upload limits."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(audio_path),
            "-ac", "1", "-ar", "16000", "-b:a", "64k",
            str(out_mp3),
        ],
        check=True,
    )
    return out_mp3


def _build_multipart(fields, file_field, file_path):
    boundary = f"----lyricvideo{uuid.uuid4().hex}"
    chunks = []
    for name, value in fields:
        chunks.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    fname = file_path.name.replace('"', "_")
    chunks.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{file_field}"; filename="{fname}"\r\n'
        f"Content-Type: audio/mpeg\r\n\r\n".encode("utf-8")
    )
    chunks.append(file_path.read_bytes())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    return body, f"multipart/form-data; boundary={boundary}"


def transcribe_openai(audio_path, language=None, save_segments_to=None):
    """Get word timestamps via OpenAI whisper-1 transcription API."""
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set in environment")

    with tempfile.TemporaryDirectory(prefix="lyric-video-openai-") as td:
        src = audio_path
        if audio_path.stat().st_size > MAX_UPLOAD_MB * 1024 * 1024 or audio_path.suffix.lower() != ".mp3":
            src = _compress_audio_mp3(audio_path, Path(td) / "speech.mp3")

        print(
            f"[whisper] aligning via OpenAI {OPENAI_MODEL} on {src.name} "
            f"({src.stat().st_size / 1e6:.1f} MB)...",
            flush=True,
        )
        fields = [
            ("model", OPENAI_MODEL),
            ("response_format", "verbose_json"),
            ("timestamp_granularities[]", "word"),
            ("timestamp_granularities[]", "segment"),
        ]
        if language:
            fields.append(("language", language))

        body, content_type = _build_multipart(fields, "file", src)
        req = urllib.request.Request(
            OPENAI_API_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": content_type,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                raw_json = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", "replace")[-600:]
            raise RuntimeError(f"OpenAI transcription API HTTP {e.code}: {err_body}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"OpenAI transcription API request failed: {e.reason}") from e

    data = json.loads(raw_json)
    if save_segments_to is not None:
        try:
            Path(save_segments_to).write_text(json.dumps(data, indent=2), encoding="utf-8")
            print(f"[whisper] saved segments JSON: {save_segments_to}", flush=True)
        except OSError as e:
            print(f"[whisper] could not save segments JSON to {save_segments_to}: {e}", file=sys.stderr)

    words = []
    for w in data.get("words", []):
        text = (w.get("word") or "").strip()
        if not text:
            continue
        try:
            words.append({"word": text, "start": float(w["start"]), "end": float(w["end"])})
        except (KeyError, ValueError, TypeError):
            continue

    if not words:
        raise RuntimeError("OpenAI whisper-1 returned no word-level timestamps")
    return words


def transcribe_local(audio_path, model="small", language=None, save_segments_to=None):
    """Get word timestamps via local openai-whisper CLI or python module."""
    whisper_bin = shutil.which("whisper")
    with tempfile.TemporaryDirectory(prefix="lyric-video-whisper-") as td:
        work_dir = Path(td)
        if whisper_bin is not None:
            cmd = [
                whisper_bin, str(audio_path),
                "--model", model,
                "--word_timestamps", "True",
                "--output_format", "json",
                "--output_dir", str(work_dir),
                "--verbose", "False",
            ]
            if language:
                cmd += ["--language", language]

            print(f"[whisper] aligning lyrics locally against {audio_path.name} (model={model})...", flush=True)
            print("+", " ".join(cmd), flush=True)
            subprocess.run(cmd, check=True)

            json_path = work_dir / (audio_path.stem + ".json")
            if not json_path.exists():
                candidates = list(work_dir.glob("*.json"))
                if not candidates:
                    raise RuntimeError(f"whisper did not produce a JSON output in {work_dir}")
                json_path = candidates[0]

            if save_segments_to is not None:
                try:
                    shutil.copyfile(json_path, save_segments_to)
                    print(f"[whisper] saved segments JSON: {save_segments_to}", flush=True)
                except OSError as e:
                    print(f"[whisper] could not save segments JSON to {save_segments_to}: {e}", file=sys.stderr)

            data = json.loads(json_path.read_text(encoding="utf-8"))
        else:
            try:
                import whisper  # type: ignore
            except ImportError as e:
                raise RuntimeError(
                    "local `whisper` CLI / python module not found (install: pip install -U openai-whisper)"
                ) from e
            print(f"[whisper] aligning lyrics locally via python module (model={model})...", flush=True)
            data = whisper.load_model(model).transcribe(
                str(audio_path),
                language=language or None,
                word_timestamps=True,
                verbose=False,
            )
            if save_segments_to is not None:
                try:
                    Path(save_segments_to).write_text(json.dumps(data, indent=2), encoding="utf-8")
                    print(f"[whisper] saved segments JSON: {save_segments_to}", flush=True)
                except OSError as e:
                    print(f"[whisper] could not save segments JSON to {save_segments_to}: {e}", file=sys.stderr)

    words = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            text = (w.get("word") or "").strip()
            if not text:
                continue
            try:
                words.append({"word": text, "start": float(w["start"]), "end": float(w["end"])})
            except (KeyError, ValueError, TypeError):
                continue

    if not words:
        raise RuntimeError(
            "local whisper returned no word-level timestamps; upgrade with `pip install -U openai-whisper`"
        )
    return words


def transcribe_words(audio_path, backend="auto", model="small", language=None, cache=None, save_segments_to=None):
    """Return word timestamps [{"word", "start", "end"}], using cache or selected backend."""
    if cache is not None and cache.is_file():
        cached = json.loads(cache.read_text(encoding="utf-8"))
        words = [
            {"word": str(w["word"]), "start": float(w["start"]), "end": float(w["end"])}
            for w in cached
            if (w.get("word") or "").strip()
        ]
        print(f"[whisper] loaded {len(words)} words from cache: {cache}", flush=True)
        return words

    if backend == "auto":
        order = ["openai", "local"] if os.environ.get("OPENAI_API_KEY", "").strip() else ["local"]
    elif backend == "openai":
        order = ["openai"]
    else:
        order = ["local"]

    errors = []
    for be in order:
        try:
            if be == "openai":
                words = transcribe_openai(audio_path, language=language, save_segments_to=save_segments_to)
            else:
                words = transcribe_local(
                    audio_path, model=model, language=language, save_segments_to=save_segments_to
                )
            print(f"[whisper] got {len(words)} words via {be}", flush=True)
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(words, indent=1), encoding="utf-8")
                print(f"[whisper] cached words: {cache}", flush=True)
            return words
        except Exception as exc:
            print(f"[whisper] {be} backend failed: {exc}", file=sys.stderr)
            errors.append(f"{be}: {exc}")

    sys.exit(
        "could not obtain whisper word timestamps (" + "; ".join(errors) + ").\n"
        "  API option:   export OPENAI_API_KEY=... (uses whisper-1)\n"
        "  Local option: pip install -U openai-whisper\n"
        "  Or pass pre-timed lyrics (.lrc / .srt / .vtt / .tsv / .json)."
    )


def _match_run(toks, stream, start, slack=4):
    """Match toks against stream[start:], allowing small gaps. Returns (score, end_index)."""
    i, hits, end = start, 0, start
    for tok in toks:
        found = -1
        for j in range(i, min(len(stream), i + slack + 1)):
            if _starts(tok, stream[j]):
                found = j
                break
        if found >= 0:
            hits += 1
            end = found
            i = found + 1
        else:
            i += 1
    return hits / len(toks), end


def interpolate_gaps(results, song_dur):
    """Spread unmatched lines evenly across the gap between their matched neighbors."""
    i = 0
    while i < len(results):
        if results[i]["start"] is not None:
            i += 1
            continue
        j = i
        while j < len(results) and results[j]["start"] is None:
            j += 1
        prev_end = results[i - 1]["end"] if i > 0 and results[i - 1]["end"] is not None else 0.0
        if j < len(results):
            gap_end = results[j]["start"]
        else:
            gap_end = min(song_dur, prev_end + 4.0 * (j - i))
        n = j - i
        step = max(MIN_LINE_LEN, (gap_end - prev_end) / max(n, 1))
        for k in range(n):
            start_t = round(prev_end + k * step + 0.1, 3)
            end_t = round(max(start_t + MIN_LINE_LEN, prev_end + (k + 1) * step), 3)
            results[i + k]["start"] = start_t
            results[i + k]["end"] = end_t
            results[i + k]["estimated"] = True
        i = j


def align_lines_to_words(lyric_lines, whisper_words, max_lookahead=400, near=60,
                         interpolate=True, song_dur=600.0):
    """Monotonic first-strong-match alignment of lyric lines onto a whisper word stream.

    Takes the first match scoring >= 0.75 so a cleaner repeated chorus later in the
    song does not steal an earlier line, allows skipping a mis-heard leading word on
    longer lines, trims isolated stray lead words (> 2.5s gap), and optionally
    interpolates unmatched lines between matched neighbors.
    """
    stream = [normalize_word(w["word"]) for w in whisper_words]
    cursor = 0
    results = []
    matched_count = 0

    for idx, line in enumerate(lyric_lines):
        toks = tokenize_line(line)
        if not toks:
            continue

        pick = None
        limit = min(len(whisper_words), cursor + max(max_lookahead, len(toks) * 6))
        for skip in (0, 1) if len(toks) > 3 else (0,):
            tk = toks[skip:]
            best = None  # (score, si, ei)
            for si in range(cursor, limit):
                if not _starts(tk[0], stream[si]):
                    continue
                score, ei = _match_run(tk, stream, si)
                if score >= 0.75:
                    best = (score, si, ei)
                    break
                if score >= 0.55 and si - cursor <= near and (best is None or score > best[0]):
                    best = (score, si, ei)
            if best:
                pick = best
                break

        if pick is not None:
            _, si, ei = pick
            ei = max(ei, si)
            for _ in range(2):  # isolated first word far ahead of rest is a whisper stray
                if si < ei and whisper_words[si + 1]["start"] - whisper_words[si]["end"] > 2.5:
                    si += 1
            start_t = whisper_words[si]["start"]
            end_t = max(whisper_words[ei]["end"], start_t + MIN_LINE_LEN)
            results.append({"text": line, "start": round(start_t, 3), "end": round(end_t, 3), "estimated": False})
            cursor = ei + 1
            matched_count += 1
        else:
            cursor_t = whisper_words[cursor]["start"] if cursor < len(whisper_words) else -1.0
            print(
                f"[align] unmatched line {idx + 1} at cursor t={cursor_t:.2f}s: {line!r}",
                file=sys.stderr,
            )
            results.append({"text": line, "start": None, "end": None, "estimated": True})

    if matched_count == 0:
        sys.exit(
            "could not align any lyric lines to the whisper transcript. "
            "Likely causes: wrong audio, wrong language, or lyrics that don't match the audio."
        )

    unmatched = len(results) - matched_count
    if interpolate:
        if unmatched > 0:
            interpolate_gaps(results, song_dur)
        rows = [(r["start"], r["end"], r["text"]) for r in results]
        print(
            f"[align] matched {matched_count}/{len(results)} lyric lines"
            + (f", interpolated {unmatched}" if unmatched else ""),
            flush=True,
        )
    else:
        rows = [(r["start"], r["end"], r["text"]) for r in results if r["start"] is not None]
        print(
            f"[align] matched {matched_count} of {len(results)} lyric lines ({unmatched} skipped)",
            flush=True,
        )

    if unmatched > 0:
        print(
            f"[align] tip: pass `--save-aligned-lyrics aligned.tsv` to capture timestamps "
            f"(plus whisper's .segments.json) and hand-adjust the {unmatched} unmatched line(s), "
            f"then re-run with `--lyrics aligned.tsv`.",
            file=sys.stderr,
        )

    return tighten_rows(rows)


# --------------------------------------------------------------------------- #
# Subtitle builders (ASS, SRT, VTT)
# --------------------------------------------------------------------------- #

def tighten_rows(rows):
    ordered = sorted(rows, key=lambda r: r[0])
    mutable = [[float(s), max(float(e), float(s) + MIN_LINE_LEN), t] for s, e, t in ordered]
    for i in range(len(mutable) - 1):
        if mutable[i][1] > mutable[i + 1][0] - GAP:
            mutable[i][1] = max(mutable[i][0] + MIN_LINE_LEN, mutable[i + 1][0] - GAP)
    return [(s, e, t) for s, e, t in mutable]


def _split_ms(t):
    total_ms = max(0, round(float(t) * 1000))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return h, m, s, ms


def fmt_ass_time(t):
    h, m, s, ms = _split_ms(t)
    cs = ms // 10
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def fmt_srt_time(t):
    h, m, s, ms = _split_ms(t)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_vtt_time(t):
    h, m, s, ms = _split_ms(t)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _escape_ass_text(text):
    text = text.replace("{", r"\{").replace("}", r"\}")
    return text.replace("\n", r"\N")


def build_ass(rows, out_path, font, font_size):
    rows = tighten_rows(rows)
    events = []
    for start, end, text in rows:
        events.append(
            f"Dialogue: 0,{fmt_ass_time(start)},{fmt_ass_time(end)},Lyric,,0,0,0,,"
            f"{{\\fad(220,220)}}{_escape_ass_text(text)}"
        )
    body = ASS_HEADER_TMPL.format(font=font, font_size=font_size) + "\n".join(events) + "\n"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(body, encoding="utf-8")


def build_srt(rows, out_path):
    rows = tighten_rows(rows)
    blocks = []
    for idx, (start, end, text) in enumerate(rows, 1):
        blocks.append(f"{idx}\n{fmt_srt_time(start)} --> {fmt_srt_time(end)}\n{text}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def build_vtt(rows, out_path):
    rows = tighten_rows(rows)
    blocks = ["WEBVTT"]
    for start, end, text in rows:
        blocks.append(f"{fmt_vtt_time(start)} --> {fmt_vtt_time(end)}\n{text}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def escape_ass_path(p):
    s = str(p)
    for ch in ("\\", ":", "'", "[", "]", ",", ";"):
        s = s.replace(ch, "\\" + ch)
    return s


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def require(binary, hint):
    if shutil.which(binary) is None:
        sys.exit(f"required binary not on PATH: {binary} — {hint}")


def main():
    ap = argparse.ArgumentParser(
        description="Combine audio + video + lyrics into a subtitled music video (or SRT/VTT captions)"
    )
    ap.add_argument("--audio", required=True, help="Audio file (mp3/wav/m4a/...)")
    ap.add_argument("--video", help="Video file at least as long as the audio (omit for captions-only mode)")
    ap.add_argument(
        "--lyrics",
        help="Lyrics file (.lrc/.srt/.vtt/.tsv/.json used as-is, .txt auto-aligned). "
             "Omit to read embedded ID3 lyrics from the audio file.",
    )
    ap.add_argument("--out", help="Output mp4 path (required when --video is given)")
    ap.add_argument("--font", default="Liberation Sans")
    ap.add_argument("--font-size", type=int, default=46)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preset", default="medium")
    ap.add_argument("--ass", help="Path for the generated .ass (default: alongside output)")
    ap.add_argument("--keep-ass", action="store_true", help="Keep the generated .ass file")
    ap.add_argument("--srt", help="Also write an SRT caption sidecar to this path")
    ap.add_argument("--vtt", help="Also write a WebVTT caption sidecar to this path")
    ap.add_argument("--no-faststart", action="store_true", help="Skip the faststart remux pass")
    ap.add_argument(
        "--backend", default="auto", choices=["auto", "openai", "local"],
        help="Whisper backend for plain-text alignment (auto tries OpenAI whisper-1 when OPENAI_API_KEY is set, else local)",
    )
    ap.add_argument(
        "--whisper-model", default="small",
        help="local whisper model for plain-text alignment (tiny/base/small/medium/large)",
    )
    ap.add_argument(
        "--whisper-language", default=None,
        help="language hint for whisper (e.g. 'en'). Auto-detected if omitted.",
    )
    ap.add_argument(
        "--words-cache",
        help="Path to cache/load whisper word-level timestamps JSON across runs",
    )
    ap.add_argument(
        "--no-interpolate", action="store_true",
        help="Drop unmatched lines instead of interpolating them between matched neighbors",
    )
    ap.add_argument(
        "--save-aligned-lyrics",
        help="After whisper alignment, also write a .tsv of (start, end, text) "
             "to this path. Lets you re-use the alignment without re-running whisper. "
             "Whisper's raw segments.json is saved alongside (same stem, .segments.json) "
             "when the backend provides it.",
    )
    ap.add_argument(
        "--max-lookahead", type=int, default=400,
        help="Max whisper words searched ahead of the alignment cursor for the next "
             "lyric match. Default 400 covers ~2-3 minutes of vocals.",
    )
    args = ap.parse_args()

    if bool(args.video) != bool(args.out):
        sys.exit("--video and --out must be provided together (omit both for captions-only mode)")

    has_sidecar = any((args.srt, args.vtt, args.ass, args.save_aligned_lyrics))
    if not args.video and not has_sidecar:
        sys.exit(
            "nothing to write: pass --video + --out for a video, or at least one of "
            "--srt / --vtt / --ass / --save-aligned-lyrics for captions-only output."
        )

    require("ffmpeg", "install via your package manager (e.g. `sudo apt install ffmpeg`)")
    require("ffprobe", "ships with ffmpeg")

    audio = Path(args.audio).resolve()
    if not audio.exists():
        sys.exit(f"missing input: {audio}")

    if args.lyrics:
        lyrics_path = Path(args.lyrics).resolve()
        if not lyrics_path.exists():
            sys.exit(f"missing input: {lyrics_path}")
        mode, content = parse_lyrics(lyrics_path)
    else:
        raw_id3 = lyrics_from_id3(audio)
        if not raw_id3.strip():
            sys.exit(
                f"no --lyrics given and no embedded ID3 lyrics found in {audio.name}. "
                f"Pass --lyrics <file>."
            )
        print(f"[lyrics] extracted from {audio.name} ID3 tag", flush=True)
        mode, content = "plain", parse_plain_text(raw_id3)

    if mode == "plain":
        if not content:
            sys.exit("no usable lyric lines found")
        print(f"plain-text lyrics: {len(content)} lines, running whisper alignment...", flush=True)
        segments_dest = None
        if args.save_aligned_lyrics:
            aligned = Path(args.save_aligned_lyrics).resolve()
            aligned.parent.mkdir(parents=True, exist_ok=True)
            segments_dest = aligned.with_suffix(".segments.json")
        cache_path = Path(args.words_cache).resolve() if args.words_cache else None
        words = transcribe_words(
            audio,
            backend=args.backend,
            model=args.whisper_model,
            language=args.whisper_language,
            cache=cache_path,
            save_segments_to=segments_dest,
        )
        song_dur = ffprobe_duration(audio)
        rows = align_lines_to_words(
            content,
            words,
            max_lookahead=args.max_lookahead,
            interpolate=not args.no_interpolate,
            song_dur=song_dur,
        )

        if args.save_aligned_lyrics:
            with open(aligned, "w", encoding="utf-8") as f:
                for start, end, text in rows:
                    f.write(f"{start:.2f}\t{end:.2f}\t{text}\n")
            print(f"saved aligned lyrics: {aligned}", flush=True)
    else:
        rows = tighten_rows(content)
        if not rows:
            sys.exit(f"no lyric lines parsed from {args.lyrics}")

    print(f"using {len(rows)} timed lines (first: {rows[0][0]:.2f}s, last: {rows[-1][0]:.2f}s)", flush=True)

    if args.srt:
        srt_path = Path(args.srt).resolve()
        build_srt(rows, srt_path)
        print(f"wrote {srt_path}", flush=True)

    if args.vtt:
        vtt_path = Path(args.vtt).resolve()
        build_vtt(rows, vtt_path)
        print(f"wrote {vtt_path}", flush=True)

    if not args.video:
        if args.ass:
            ass_path = Path(args.ass).resolve()
            build_ass(rows, ass_path, args.font, args.font_size)
            print(f"wrote {ass_path}", flush=True)
        return

    video = Path(args.video).resolve()
    if not video.exists():
        sys.exit(f"missing input: {video}")
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    ass_path = Path(args.ass).resolve() if args.ass else out.with_suffix(".ass")
    build_ass(rows, ass_path, args.font, args.font_size)
    print(f"wrote {ass_path}", flush=True)

    tmp = out.with_suffix(".tmp.mp4")
    filter_str = f"ass={escape_ass_path(ass_path)}"

    run([
        "ffmpeg", "-y", "-loglevel", "error", "-stats",
        "-i", str(video),
        "-i", str(audio),
        "-vf", filter_str,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264",
        "-crf", str(args.crf),
        "-preset", args.preset,
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(tmp),
    ])

    if args.no_faststart:
        os.replace(tmp, out)
    else:
        run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(tmp),
            "-c", "copy",
            "-movflags", "+faststart",
            str(out),
        ])
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass

    if not args.keep_ass and not args.ass:
        try:
            ass_path.unlink()
        except FileNotFoundError:
            pass

    size_mb = out.stat().st_size / 1024 / 1024
    print(f"done: {out} ({size_mb:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()
