// Splits writing, subtitles and video into drip-feed parts.
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { extname, join } from "node:path";

const run = promisify(execFile);

export const DEPTH_CHUNKS = {
  writing: { quick: 6, standard: 15, deep: 30 },
  video: { quick: 6, standard: 10, deep: 20 },
};

export function wordCount(s) {
  return (s.match(/\S+/g) || []).length;
}

// Groups paragraphs into about `target` parts without ever splitting a paragraph; headings stick to what follows.
export function chunkText(text, target) {
  const blocks = text.replace(/\r\n/g, "\n").split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean);
  const paras = [];
  let pending = "";
  for (const b of blocks) {
    if (/^#{1,6}\s/.test(b) && !b.includes("\n")) { pending += (pending ? "\n\n" : "") + b; continue; }
    paras.push(pending ? `${pending}\n\n${b}` : b);
    pending = "";
  }
  if (pending) paras.push(pending);
  if (paras.length <= target) return paras;
  const total = paras.reduce((n, p) => n + wordCount(p), 0);
  const goal = total / target;
  const chunks = [];
  let cur = [];
  let words = 0;
  for (const p of paras) {
    const w = wordCount(p);
    if (cur.length && words + w / 2 > goal) { chunks.push(cur.join("\n\n")); cur = []; words = 0; }
    cur.push(p);
    words += w;
  }
  if (cur.length) chunks.push(cur.join("\n\n"));
  return chunks;
}

// Parses SRT or WebVTT into [{start, end, text}] in seconds.
export function parseSubtitles(raw) {
  const cues = [];
  const toSec = (t) => {
    const m = t.trim().replace(",", ".").match(/(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)/);
    if (!m) return null;
    return (Number(m[1] || 0) * 3600) + Number(m[2]) * 60 + Number(m[3]);
  };
  for (const block of raw.replace(/\r\n/g, "\n").split(/\n\s*\n/)) {
    const lines = block.split("\n").filter(Boolean);
    const idx = lines.findIndex((l) => l.includes("-->"));
    if (idx < 0) continue;
    const [a, b] = lines[idx].split("-->");
    const start = toSec(a);
    const end = toSec(b.split(/\s+/).filter(Boolean)[0] || "");
    const text = lines.slice(idx + 1).join(" ").replace(/<[^>]+>/g, "").replace(/\{[^}]+\}/g, "").trim();
    if (start != null && text) cues.push({ start, end: end ?? start, text });
  }
  return cues;
}

export function cuesBetween(cues, start, end) {
  return cues.filter((c) => c.start >= start && c.start < end).map((c) => c.text).join(" ").replace(/\s+/g, " ").trim();
}

export async function probe(path) {
  const { stdout } = await run("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-show_entries", "stream=index,codec_type,codec_name", "-of", "json", path]);
  const j = JSON.parse(stdout);
  return {
    duration: Number(j.format?.duration || 0),
    hasAudio: (j.streams || []).some((s) => s.codec_type === "audio"),
    subtitleIndex: (j.streams || []).filter((s) => s.codec_type === "subtitle").map((s) => s.index)[0] ?? null,
  };
}

export async function extractSubtitles(path, outPath) {
  await run("ffmpeg", ["-v", "error", "-y", "-i", path, "-map", "0:s:0", outPath]);
  return parseSubtitles(readFileSync(outPath, "utf8"));
}

export async function sceneCuts(path, threshold = 0.3) {
  try {
    const { stderr } = await run("ffmpeg", ["-hide_banner", "-i", path, "-an", "-sn", "-vf", `scale=320:-2,select='gt(scene,${threshold})',showinfo`, "-f", "null", "-"], { maxBuffer: 64 * 1024 * 1024 });
    return [...stderr.matchAll(/pts_time:([\d.]+)/g)].map((m) => Number(m[1]));
  } catch {
    return [];
  }
}

// Even slices of the runtime, each boundary moved to the nearest scene cut within a quarter slice.
export function planVideoChunks(duration, n, cuts = []) {
  const len = duration / n;
  const bounds = [0];
  for (let k = 1; k < n; k++) {
    const ideal = k * len;
    let best = ideal;
    let bestDist = len / 4;
    for (const c of cuts) {
      const d = Math.abs(c - ideal);
      if (d < bestDist) { best = c; bestDist = d; }
    }
    if (best - bounds[bounds.length - 1] >= Math.min(3, len / 2)) bounds.push(best);
  }
  bounds.push(duration);
  const chunks = [];
  for (let i = 0; i < bounds.length - 1; i++) chunks.push({ start: bounds[i], end: bounds[i + 1] });
  return chunks;
}

export async function cutVideo(path, start, end, outPath, height = 480) {
  await run("ffmpeg", [
    "-v", "error", "-y", "-ss", start.toFixed(3), "-i", path, "-t", (end - start).toFixed(3),
    "-vf", `scale=-2:${height}`, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
    "-c:a", "aac", "-b:a", "96k", "-sn", "-movflags", "+faststart", outPath,
  ]);
}

// Frames for testers that can't take video: about one per second, at most `max` per part.
export async function extractFrames(path, start, end, outDir, max = 8) {
  const len = end - start;
  const fps = Math.min(1, max / Math.max(len, 0.1));
  await run("ffmpeg", ["-v", "error", "-y", "-ss", start.toFixed(3), "-i", path, "-t", len.toFixed(3), "-vf", `fps=${fps.toFixed(4)},scale=640:-2`, "-q:v", "4", join(outDir, "frame_%02d.jpg")]);
  return readdirSync(outDir).filter((f) => f.startsWith("frame_")).sort().map((f) => join(outDir, f));
}

export function listImages(dir) {
  const exts = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif"]);
  if (!existsSync(dir)) throw new Error(`No such folder: ${dir}`);
  return readdirSync(dir)
    .filter((f) => exts.has(extname(f).toLowerCase()))
    .sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
    .map((f) => join(dir, f));
}

export function fmtTime(s) {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  const h = Math.floor(m / 60);
  return h ? `${h}:${String(m % 60).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
}
