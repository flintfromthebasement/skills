// Tester backends: a fresh `claude -p` session (no tools, no project context) or a Gemini chat.
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { existsSync, readFileSync, statSync } from "node:fs";
import { mkdir } from "node:fs/promises";
import { extname, join } from "node:path";

const IMAGE_TYPES = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif" };

export function imageMime(path) {
  return IMAGE_TYPES[extname(path).toLowerCase()] || "image/png";
}

// Runs one turn of a `claude -p` session from an empty folder so no CLAUDE.md, hooks, MCP servers or tools leak in.
export class ClaudeTester {
  constructor({ name, model = "haiku", system, cwd, sessionId = null, effort = null }) {
    this.kind = "claude";
    this.name = name;
    this.model = model;
    this.system = system;
    this.cwd = cwd;
    this.sessionId = sessionId;
    this.started = Boolean(sessionId);
    this.effort = effort;
    this.cost = 0;
    this.tokens = { input: 0, output: 0, cacheRead: 0 };
  }

  state() {
    return { kind: this.kind, name: this.name, model: this.model, sessionId: this.sessionId, cwd: this.cwd, system: this.system };
  }

  async send(parts) {
    await mkdir(this.cwd, { recursive: true });
    const content = parts.map((p) => {
      if (p.type === "text") return { type: "text", text: p.text };
      if (p.type === "image") {
        return { type: "image", source: { type: "base64", media_type: imageMime(p.path), data: readFileSync(p.path).toString("base64") } };
      }
      if (p.type === "video") throw new Error("The claude tester can't watch video files; use --provider gemini or frames");
      throw new Error(`Unknown part type ${p.type}`);
    });
    const args = [
      "-p",
      "--model", this.model,
      "--setting-sources", "",
      "--strict-mcp-config",
      "--tools", "",
      "--input-format", "stream-json",
      "--output-format", "stream-json",
      "--verbose",
      "--system-prompt", this.system,
    ];
    if (this.effort) args.push("--effort", this.effort);
    if (!this.sessionId) this.sessionId = randomUUID();
    args.push(this.started ? "--resume" : "--session-id", this.sessionId);
    const line = JSON.stringify({ type: "user", message: { role: "user", content } }) + "\n";
    const out = await runProcess(process.env.FRESH_EYES_CLAUDE_BIN || "claude", args, line, this.cwd, 300000);
    this.started = true;
    let result = null;
    for (const raw of out.stdout.split("\n")) {
      if (!raw.trim()) continue;
      let ev;
      try { ev = JSON.parse(raw); } catch { continue; }
      if (ev.type === "result") result = ev;
    }
    if (!result) throw new Error(`claude -p returned no result (exit ${out.code}): ${out.stderr.slice(-800)}`);
    if (result.is_error) throw new Error(`claude -p error: ${String(result.result || result.subtype).slice(0, 800)}`);
    const u = result.usage || {};
    this.cost += result.total_cost_usd || 0;
    this.tokens.input += (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0);
    this.tokens.cacheRead += u.cache_read_input_tokens || 0;
    this.tokens.output += u.output_tokens || 0;
    return String(result.result || "");
  }
}

function runProcess(cmd, args, stdin, cwd, timeoutMs) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { cwd, stdio: ["pipe", "pipe", "pipe"], env: { ...process.env } });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => { child.kill("SIGTERM"); reject(new Error(`${cmd} timed out after ${timeoutMs / 1000}s`)); }, timeoutMs);
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });
    child.on("error", (e) => { clearTimeout(timer); reject(e); });
    child.on("close", (code) => { clearTimeout(timer); resolve({ code, stdout, stderr }); });
    child.stdin.end(stdin);
  });
}

// --- Gemini ---------------------------------------------------------------

const GEMINI_KEYS = ["GEMINI_API_KEY", "GOOGLE_AI_API_KEY", "GOOGLE_API_KEY", "GEMINI_PRO_API_KEY"];
export const GEMINI_DEFAULT_MODEL = "gemini-3.8-flash";
const GEMINI_FALLBACK_MODEL = "gemini-3.6-flash";
const API = "https://generativelanguage.googleapis.com";

let cachedKey = null;
// Reads NAME from the environment or ~/.env without printing it.
export function envValue(name) {
  if (process.env[name]) return process.env[name];
  const envPath = join(process.env.HOME || "", ".env");
  if (!existsSync(envPath)) return null;
  for (const line of readFileSync(envPath, "utf8").split("\n")) {
    const m = line.match(/^([A-Z_][A-Z0-9_]*)\s*=\s*(.*)$/);
    if (m && m[1] === name) return m[2].trim().replace(/^(['"])(.*)\1$/, "$2");
  }
  return null;
}

export function geminiKey() {
  if (cachedKey) return cachedKey;
  for (const k of GEMINI_KEYS) if (process.env[k]) return (cachedKey = process.env[k]);
  const envPath = join(process.env.HOME || "", ".env");
  if (existsSync(envPath)) {
    const found = {};
    for (const line of readFileSync(envPath, "utf8").split("\n")) {
      const m = line.match(/^([A-Z_][A-Z0-9_]*)\s*=\s*(.*)$/);
      if (m && GEMINI_KEYS.includes(m[1])) found[m[1]] = m[2].trim().replace(/^(['"])(.*)\1$/, "$2");
    }
    for (const k of GEMINI_KEYS) if (found[k]) return (cachedKey = found[k]);
  }
  return null;
}

export async function geminiUpload(path, mimeType) {
  const key = geminiKey();
  const size = statSync(path).size;
  const init = await fetch(`${API}/upload/v1beta/files`, {
    method: "POST",
    headers: {
      "x-goog-api-key": key,
      "X-Goog-Upload-Protocol": "resumable",
      "X-Goog-Upload-Command": "start",
      "X-Goog-Upload-Header-Content-Length": String(size),
      "X-Goog-Upload-Header-Content-Type": mimeType,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ file: { displayName: path.split("/").pop() } }),
  });
  if (!init.ok) throw new Error(`Gemini upload start failed (HTTP ${init.status}): ${(await init.text()).slice(0, 300)}`);
  const url = init.headers.get("x-goog-upload-url");
  const up = await fetch(url, {
    method: "POST",
    headers: { "Content-Length": String(size), "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize" },
    body: readFileSync(path),
  });
  if (!up.ok) throw new Error(`Gemini upload failed (HTTP ${up.status}): ${(await up.text()).slice(0, 300)}`);
  let file = (await up.json()).file;
  for (let i = 0; i < 120 && file.state === "PROCESSING"; i++) {
    await new Promise((r) => setTimeout(r, 2000));
    const res = await fetch(`${API}/v1beta/${file.name}`, { headers: { "x-goog-api-key": key } });
    if (!res.ok) throw new Error(`Gemini file poll failed (HTTP ${res.status})`);
    file = await res.json();
  }
  if (file.state !== "ACTIVE") throw new Error(`Gemini file ${file.name} ended in state ${file.state}`);
  return { name: file.name, uri: file.uri, mimeType };
}

export async function geminiDelete(name) {
  try {
    await fetch(`${API}/v1beta/${name}`, { method: "DELETE", headers: { "x-goog-api-key": geminiKey() } });
  } catch { /* best effort */ }
}

// A Gemini chat that keeps the tester's own words but only the last few video parts, like human memory.
export class GeminiTester {
  constructor({ name, model = GEMINI_DEFAULT_MODEL, system, history = [], keepMedia = 3, mediaResolution = null }) {
    this.kind = "gemini";
    this.name = name;
    this.model = model;
    this.system = system;
    this.history = history;
    this.keepMedia = keepMedia;
    this.mediaResolution = mediaResolution;
    this.cost = 0;
    this.tokens = { input: 0, output: 0, cacheRead: 0 };
  }

  state() {
    return { kind: this.kind, name: this.name, model: this.model, system: this.system, history: this.history };
  }

  async send(parts) {
    if (!geminiKey()) throw new Error(`No Gemini API key (${GEMINI_KEYS.join(" / ")}) in the environment or ~/.env`);
    const gParts = parts.map((p) => {
      if (p.type === "text") return { text: p.text };
      if (p.type === "image") return { inline_data: { mime_type: imageMime(p.path), data: readFileSync(p.path).toString("base64") } };
      if (p.type === "video") return { file_data: { file_uri: p.uri, mime_type: p.mimeType }, _label: p.label };
      throw new Error(`Unknown part type ${p.type}`);
    });
    this.history.push({ role: "user", parts: gParts });
    const payload = {
      system_instruction: { parts: [{ text: this.system }] },
      contents: this.trimmedHistory(),
    };
    if (this.mediaResolution) payload.generation_config = { media_resolution: `MEDIA_RESOLUTION_${this.mediaResolution.toUpperCase()}` };
    let data;
    let model = this.model;
    for (let attempt = 0; ; attempt++) {
      const res = await fetch(`${API}/v1beta/models/${model}:generateContent`, {
        method: "POST",
        headers: { "x-goog-api-key": geminiKey(), "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.ok) { data = await res.json(); break; }
      const body = (await res.text()).slice(0, 500);
      if ((res.status === 503 || res.status === 429 || res.status === 500) && attempt < 3) {
        if (attempt === 1 && model === GEMINI_DEFAULT_MODEL) model = GEMINI_FALLBACK_MODEL;
        await new Promise((r) => setTimeout(r, 4000 * (attempt + 1)));
        continue;
      }
      this.history.pop();
      throw new Error(`Gemini ${model} HTTP ${res.status}: ${body}`);
    }
    const cand = data.candidates?.[0];
    const text = (cand?.content?.parts || []).filter((p) => !p.thought && p.text).map((p) => p.text).join("").trim();
    if (!text) throw new Error(`Gemini returned no text (finishReason ${cand?.finishReason || "none"})`);
    this.history.push({ role: "model", parts: [{ text }] });
    const u = data.usageMetadata || {};
    this.tokens.input += u.promptTokenCount || 0;
    this.tokens.cacheRead += u.cachedContentTokenCount || 0;
    this.tokens.output += (u.candidatesTokenCount || 0) + (u.thoughtsTokenCount || 0);
    return text;
  }

  // Older video parts become a one-line placeholder; the tester's replies about them stay.
  trimmedHistory() {
    let seen = 0;
    const out = [];
    for (let i = this.history.length - 1; i >= 0; i--) {
      const turn = this.history[i];
      const parts = turn.parts.map((p) => {
        if (!p.file_data) return p;
        seen++;
        if (seen <= this.keepMedia) return { file_data: p.file_data };
        return { text: `[${p._label || "Earlier video part"}: you watched this earlier; you only remember what you thought about it.]` };
      });
      out.unshift({ role: turn.role, parts: parts.map(({ _label, ...rest }) => rest) });
    }
    return out;
  }
}
