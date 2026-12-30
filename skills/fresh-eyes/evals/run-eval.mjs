#!/usr/bin/env node
// Planted-flaw eval: drip-feed vs one-shot on the same pieces, scored by a judge that sees only the tester's words.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const RUNNER = resolve(HERE, "../scripts/fresh-eyes.mjs");

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) => (a.startsWith("--") ? [...acc, [a.slice(2), all[i + 1]?.startsWith("--") || all[i + 1] === undefined ? true : all[i + 1]]] : acc), []));
const reps = Number(args.reps || 2);
const conditions = String(args.conditions || "drip,oneshot").split(",");
const flaws = JSON.parse(readFileSync(join(HERE, "flaws.json"), "utf8"));
const pieces = args.pieces ? String(args.pieces).split(",") : Object.keys(flaws);
const out = resolve(args.out || join(process.env.HOME, "fresh-eyes-sessions", "_eval", new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")));
const judgeModel = args["judge-model"] || "opus";
const depth = args.depth || "standard";
mkdirSync(out, { recursive: true });

function run(cmd, argv, opts = {}) {
  return new Promise((res) => {
    const p = spawn(cmd, argv, { stdio: ["pipe", "pipe", "pipe"], ...opts });
    let stdout = "";
    let stderr = "";
    p.stdout.on("data", (d) => { stdout += d; });
    p.stderr.on("data", (d) => { stderr += d; });
    p.on("close", (code) => res({ code, stdout, stderr }));
    if (opts.input) p.stdin.end(opts.input); else p.stdin.end();
  });
}

async function pool(items, n, fn) {
  const results = [];
  let i = 0;
  await Promise.all(Array.from({ length: n }, async () => {
    while (i < items.length) { const k = i++; results[k] = await fn(items[k]); }
  }));
  return results;
}

async function ensureInput(p) {
  const path = join(HERE, p.input);
  if (!existsSync(path) && p.download) {
    mkdirSync(dirname(path), { recursive: true });
    const res = await fetch(p.download);
    if (!res.ok) throw new Error(`Download failed: ${p.download} (${res.status})`);
    writeFileSync(path, Buffer.from(await res.arrayBuffer()));
  }
  return path;
}

function testerWords(sessionDir) {
  const s = JSON.parse(readFileSync(join(sessionDir, "session.json"), "utf8"));
  const lines = [];
  for (const [, t] of Object.entries(s.testers)) {
    for (const turn of t.turns) lines.push(`[${turn.label}]\n${turn.reply.trim()}\n`);
  }
  return { text: lines.join("\n"), testers: s.testers };
}

function judgePrompt(piece, words) {
  return `You are grading a user-testing session. A tester (a model playing a person) read or watched a piece of work and thought aloud. The piece had problems planted in it. Decide, from the TESTER'S WORDS ONLY, which problems the tester noticed. You have not seen the piece; don't guess about it.

A planted problem counts as DETECTED only if the tester shows confusion, a question, or a complaint that is specifically about that problem (not general vagueness). LOCATED means the tester's evidence ties it to the right place (the right part, step, or moment) rather than only a vague end-of-session comment.

For each control, FALSE_ALARM is true only if, by the end, the tester still says they're confused about it or calls it a problem.

PLANTED PROBLEMS:
${piece.flaws.map((f) => `- ${f.id} (${f.where}): ${f.what}`).join("\n")}

CONTROLS:
${piece.controls.length ? piece.controls.map((c) => `- ${c.id}: ${c.what}`).join("\n") : "(none)"}

TESTER'S WORDS:
${words}

Reply with JSON only, no code fence:
{"flaws": {"<id>": {"detected": true|false, "located": true|false, "turn": "<turn label or empty>", "quote": "<short verbatim quote or empty>"}}, "controls": {"<id>": {"false_alarm": true|false, "quote": "<short quote or empty>"}}, "other_problems": ["<other distinct problems the tester raised, a few words each>"]}`;
}

async function judge(piece, sessionDir) {
  const { text } = testerWords(sessionDir);
  const r = await run("claude", ["-p", "--model", judgeModel, "--effort", "low", "--setting-sources", "", "--strict-mcp-config", "--tools", "", "--output-format", "json"], { input: judgePrompt(piece, text), cwd: "/tmp" });
  const res = JSON.parse(r.stdout);
  const raw = String(res.result).replace(/^```(?:json)?\s*|\s*```$/g, "");
  return { verdict: JSON.parse(raw.slice(raw.indexOf("{"), raw.lastIndexOf("}") + 1)), judgeCost: res.total_cost_usd || 0 };
}

const jobs = [];
for (const id of pieces) for (const cond of conditions) for (let r = 1; r <= reps; r++) jobs.push({ id, cond, r });

console.error(`eval: ${jobs.length} runs → ${out}`);
for (const id of pieces) flaws[id].path = await ensureInput(flaws[id]);

const results = await pool(jobs, Number(args.concurrency || 4), async (job) => {
  const p = flaws[job.id];
  const dir = join(out, job.id, `${job.cond}-${job.r}`);
  const argv = [RUNNER, "run", "--mode", p.mode, "--input", p.path, "--avatar", p.avatar, "--reason", p.reason, "--depth", depth, "--out", dir];
  if (p.mode === "video") argv.push("--lanes", "video");
  if (job.cond === "oneshot") argv.push("--oneshot");
  const started = Date.now();
  const r = await run(process.execPath, argv);
  if (r.code !== 0 || !existsSync(join(dir, "session.json"))) {
    console.error(`  ✗ ${job.id} ${job.cond}-${job.r}: ${r.stderr.slice(-400)}`);
    return { ...job, error: r.stderr.slice(-400) };
  }
  const { testers } = testerWords(dir);
  const t = Object.values(testers)[0];
  const { verdict, judgeCost } = await judge(p, dir);
  const det = Object.values(verdict.flaws).filter((f) => f.detected).length;
  console.error(`  ✓ ${job.id} ${job.cond}-${job.r}: ${det}/${p.flaws.length} detected (${Math.round((Date.now() - started) / 1000)}s)`);
  return { ...job, dir, verdict, judgeCost, testerCost: t.cost || 0, tokens: t.tokens, turns: t.turns.length, seconds: Math.round((Date.now() - started) / 1000) };
});

writeFileSync(join(out, "results.json"), JSON.stringify(results, null, 2));

const md = ["# fresh-eyes planted-flaw eval", "", `Runs: ${reps} per condition · depth ${depth} · judge ${judgeModel} · ${new Date().toISOString()}`, ""];
for (const id of pieces) {
  const p = flaws[id];
  md.push(`## ${id} (${p.mode})`, "", `| Problem | ${conditions.map((c) => `${c} detected`).join(" | ")} | ${conditions.map((c) => `${c} located`).join(" | ")} |`, `|---|${conditions.map(() => "---").join("|")}|${conditions.map(() => "---").join("|")}|`);
  const rows = (c) => results.filter((x) => x.id === id && x.cond === c && x.verdict);
  for (const f of p.flaws) {
    const cell = (c, key) => { const rs = rows(c); return `${rs.filter((x) => x.verdict.flaws[f.id]?.[key]).length}/${rs.length}`; };
    md.push(`| ${f.id} | ${conditions.map((c) => cell(c, "detected")).join(" | ")} | ${conditions.map((c) => cell(c, "located")).join(" | ")} |`);
  }
  for (const k of p.controls) {
    md.push(`| control: ${k.id} (false alarms) | ${conditions.map((c) => { const rs = rows(c); return `${rs.filter((x) => x.verdict.controls?.[k.id]?.false_alarm).length}/${rs.length}`; }).join(" | ")} | ${conditions.map(() => "").join(" | ")} |`);
  }
  md.push("");
  for (const c of conditions) {
    const rs = rows(c);
    const tok = rs.map((x) => (x.tokens?.input || 0) + (x.tokens?.cacheRead || 0) + (x.tokens?.output || 0));
    md.push(`- **${c}:** ${rs.length} runs, avg ${Math.round(tok.reduce((a, b) => a + b, 0) / Math.max(rs.length, 1))} tokens, avg ${Math.round(rs.reduce((a, x) => a + x.seconds, 0) / Math.max(rs.length, 1))}s; other problems raised: ${rs.map((x) => (x.verdict.other_problems || []).length).join(", ")}`);
  }
  md.push("");
}
writeFileSync(join(out, "RESULTS.md"), md.join("\n"));
console.log(join(out, "RESULTS.md"));
