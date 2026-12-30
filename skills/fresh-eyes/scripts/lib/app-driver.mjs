// Playwright driver for app sessions: screenshots in, one human-style action out.
import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

function loadPlaywright() {
  const candidates = [
    process.env.FRESH_EYES_PLAYWRIGHT_DIR,
    join(process.env.HOME || "", ".cache/fresh-eyes"),
    process.cwd(),
  ].filter(Boolean);
  for (const dir of candidates) {
    if (!existsSync(join(dir, "node_modules/playwright"))) continue;
    return createRequire(join(dir, "package.json"))("playwright");
  }
  try {
    return createRequire(import.meta.url)("playwright");
  } catch {
    throw new Error("Playwright not found. Run scripts/setup.sh (installs into ~/.cache/fresh-eyes), or set FRESH_EYES_PLAYWRIGHT_DIR.");
  }
}

// Parses `click "Save"`, `type "Email" "a@b.co"`, `select "Plan" "Gold"`, `press Enter`, `scroll down`, `back`, `done "..."`, `give up "..."`.
export function parseAction(line) {
  if (!line) return null;
  const s = line.trim().replace(/^[`*_]+|[`*_]+$/g, "");
  const quoted = [...s.matchAll(/["“”]([^"“”]*)["“”]/g)].map((m) => m[1]);
  const verb = s.toLowerCase();
  const at = verb.match(/^click\s+at\s*\(?\s*(\d+)\s*[, ]\s*(\d+)/);
  if (at) return { kind: "clickAt", x: Number(at[1]), y: Number(at[2]) };
  if (verb.startsWith("click")) return { kind: "click", target: quoted[0] ?? s.slice(5).trim(), near: nearText(s, quoted) };
  if (verb.startsWith("type")) return { kind: "type", target: quoted[0], value: quoted[1] ?? "" };
  if (verb.startsWith("select")) return { kind: "select", target: quoted[0], value: quoted[1] ?? "" };
  if (verb.startsWith("press")) return { kind: "press", key: s.slice(5).trim().replace(/["']/g, "") || "Enter" };
  if (verb.startsWith("scroll")) return { kind: "scroll", dir: verb.includes("up") ? "up" : "down" };
  if (verb.startsWith("back")) return { kind: "back" };
  if (verb.startsWith("done")) return { kind: "done", note: quoted[0] ?? s.slice(4).trim() };
  if (verb.startsWith("give up") || verb.startsWith("giveup") || verb.startsWith("quit")) return { kind: "giveup", note: quoted[0] ?? s.replace(/^give ?up|^quit/i, "").trim() };
  return { kind: "unknown", raw: s };
}

// Words after the target that say which one: `click "Buy" on the First Strike card` -> "First Strike".
function nearText(s, quoted) {
  if (quoted.length > 1) return quoted[1];
  const paren = s.match(/["“”][^"“”]*["“”]\s*\(([^)]+)\)\s*$/);
  if (paren) return paren[1].replace(/^((on|in|the)\s+)+/i, "").replace(/\s+(card|button)$/i, "").trim();
  const m = s.match(/["“”][^"“”]*["“”]\s+(?:on|in|under|inside|for|next to|beside|near|by)\s+(.+)$/i);
  if (!m) return null;
  const t = m[1].replace(/^(the|a|an)\s+/i, "").replace(/\s+(card|button|link|tab|section|panel|row|item|box|tile|one)\.?$/i, "").trim();
  return t || null;
}

export class AppDriver {
  constructor({ url, outDir, viewport = "1280x800", storageState = null, allowHosts = [], httpCredentials = null, block = [] }) {
    this.startUrl = url;
    this.outDir = outDir;
    const mobile = viewport === "mobile";
    const [w, h] = mobile ? [390, 844] : viewport.split("x").map(Number);
    this.viewport = { width: w, height: h };
    this.mobile = mobile;
    this.storageState = storageState;
    this.httpCredentials = httpCredentials;
    this.block = block.map((b) => b.toLowerCase());
    this.allowHosts = new Set([new URL(url).host, ...allowHosts]);
    this.shot = 0;
  }

  async start() {
    const { chromium } = loadPlaywright();
    this.browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
    this.context = await this.browser.newContext({
      viewport: this.viewport,
      deviceScaleFactor: 1,
      isMobile: this.mobile,
      hasTouch: this.mobile,
      storageState: this.storageState && existsSync(this.storageState) ? this.storageState : undefined,
      httpCredentials: this.httpCredentials || undefined,
    });
    this.page = await this.context.newPage();
    this.context.on("page", (p) => { this.page = p; });
    await this.page.goto(this.startUrl, { waitUntil: "domcontentloaded", timeout: 45000 });
    await this.settle();
  }

  async stop() {
    try { await this.browser?.close(); } catch { /* already closed */ }
  }

  async settle() {
    try { await this.page.waitForLoadState("networkidle", { timeout: 6000 }); } catch { /* busy pages never idle */ }
    await this.page.waitForTimeout(400);
  }

  async screenshot(label) {
    this.shot++;
    const path = join(this.outDir, `${String(this.shot).padStart(3, "0")}-${label}.png`);
    await this.page.screenshot({ path });
    const hash = createHash("sha1").update(readFileSync(path)).digest("hex");
    return { path, hash, url: this.page.url() };
  }

  addressBar() {
    const u = new URL(this.page.url());
    return `${u.host}${u.pathname}${u.search}`;
  }

  // Visible matches for the first locator strategy that finds any, trying roles a person would mean by "click X" before plain text.
  async findAll(target, kinds) {
    const p = this.page;
    const tries = [];
    if (kinds.includes("clickable")) {
      for (const role of ["button", "link", "tab", "menuitem", "checkbox", "radio", "option", "switch"]) {
        tries.push(() => p.getByRole(role, { name: target, exact: true }));
      }
      for (const role of ["button", "link", "tab", "menuitem"]) tries.push(() => p.getByRole(role, { name: target }));
      tries.push(() => p.getByText(target, { exact: true }));
      tries.push(() => p.getByText(target));
      tries.push(() => p.getByLabel(target));
    }
    if (kinds.includes("field")) {
      tries.push(() => p.getByLabel(target, { exact: true }));
      tries.push(() => p.getByLabel(target));
      tries.push(() => p.getByPlaceholder(target));
      for (const role of ["textbox", "searchbox", "combobox", "spinbutton"]) tries.push(() => p.getByRole(role, { name: target }));
    }
    for (const t of tries) {
      const loc = t();
      const n = await loc.count().catch(() => 0);
      const vis = [];
      for (let i = 0; i < Math.min(n, 12); i++) {
        const el = loc.nth(i);
        if (await el.isVisible().catch(() => false)) vis.push(el);
      }
      if (vis.length) return vis;
    }
    return [];
  }

  // Ancestor depth at which `near` text first appears around el (Infinity if never within 8 levels).
  async nearDepth(el, near) {
    return el.evaluate((node, want) => {
      const w = want.toLowerCase();
      let n = node;
      for (let d = 0; d < 8 && n; d++, n = n.parentElement) {
        if ((n.innerText || "").toLowerCase().includes(w)) return d;
      }
      return Infinity;
    }, near).catch(() => Infinity);
  }

  // One element, or { ambiguous, labels } when several match and nothing says which.
  async find(target, kinds, near = null) {
    const all = await this.findAll(target, kinds);
    if (all.length <= 1) return all[0] || null;
    if (near) {
      const depths = await Promise.all(all.map((el) => this.nearDepth(el, near)));
      const best = Math.min(...depths);
      if (best !== Infinity) return all[depths.indexOf(best)];
    }
    // Only one of them in the screenshot: that's the one the tester saw.
    const onScreen = [];
    for (const el of all) {
      const inView = await el.evaluate((n) => { const r = n.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; }).catch(() => false);
      if (inView) onScreen.push(el);
    }
    if (onScreen.length === 1) return onScreen[0];
    if (!onScreen.length) return all[0];
    all.splice(0, all.length, ...onScreen);
    const labels = await Promise.all(all.map((el) => el.evaluate((node) => {
      let n = node.parentElement;
      for (let d = 0; d < 4 && n; d++, n = n.parentElement) {
        const t = (n.innerText || "").trim().split("\n")[0].trim();
        if (t && t.length < 60 && !(node.innerText || "").includes(t)) return t;
      }
      return "";
    }).catch(() => "")));
    return { ambiguous: all.length, labels };
  }

  async visibleLabels(limit = 25) {
    return this.page.evaluate((max) => {
      const seen = new Set();
      const out = [];
      for (const el of document.querySelectorAll("a, button, [role=button], [role=tab], [role=menuitem], input, select, textarea, summary, label")) {
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height || r.bottom < 0 || r.top > innerHeight) continue;
        const text = (el.getAttribute("aria-label") || el.innerText || el.getAttribute("placeholder") || el.value || "").trim().replace(/\s+/g, " ").slice(0, 50);
        if (text && !seen.has(text)) { seen.add(text); out.push(text); }
        if (out.length >= max) break;
      }
      return out;
    }, limit);
  }

  // True when a canvas covers most of the viewport (game-style UI with no clickable text).
  async canvasHeavy() {
    return this.page.evaluate(() => [...document.querySelectorAll("canvas")].some((c) => {
      const r = c.getBoundingClientRect();
      return r.width * r.height > 0.4 * innerWidth * innerHeight;
    })).catch(() => false);
  }

  // True when a label matches any --block text (case-insensitive substring).
  blocked(label) {
    const l = (label || "").toLowerCase();
    return !!l && this.block.some((b) => l.includes(b));
  }

  // Returns a short moderator note about anything a person would have noticed failing.
  async perform(action) {
    const p = this.page;
    const before = p.url();
    try {
      switch (action.kind) {
        case "click": {
          if (this.blocked(action.target)) return `"${action.target}" is switched off for this test session, so nothing happened. Carry on as if you'd decided not to press it.`;
          const el = await this.find(action.target, ["clickable"], action.near);
          if (el && !el.ambiguous && this.block.length) {
            const label = await el.evaluate((n) => (n.innerText || n.getAttribute("aria-label") || n.value || "").trim()).catch(() => "");
            if (this.blocked(label)) return `"${label}" is switched off for this test session, so nothing happened. Carry on as if you'd decided not to press it.`;
          }
          if (el?.ambiguous) {
            const where = el.labels.filter(Boolean).map((l) => `"${l}"`).join(", ");
            return `There are ${el.ambiguous} things labeled "${action.target}" on screen${action.near ? `, and none of them is near "${action.near}"` : ""}, so nothing was clicked. Say which one, like: click "${action.target}" on the <name> card${where ? ` (they sit near: ${where})` : ""}.`;
          }
          if (!el) return `You looked for "${action.target}" but there is nothing on screen labeled that as a button or link. (Labeled things you can see include: ${(await this.visibleLabels()).map((l) => `"${l}"`).join(", ")}.) If it's drawn inside a game or picture, click it by position: click at X,Y.`;
          await el.scrollIntoViewIfNeeded().catch(() => {});
          await el.click({ timeout: 6000 });
          break;
        }
        case "type": {
          const el = await this.find(action.target, ["field"]);
          if (!el) return `You looked for a field called "${action.target}" but couldn't find one on screen.`;
          await el.click({ timeout: 6000 }).catch(() => {});
          await el.fill(action.value, { timeout: 6000 });
          break;
        }
        case "select": {
          const el = await this.find(action.target, ["field"]);
          if (!el) return `You looked for a dropdown called "${action.target}" but couldn't find one on screen.`;
          await el.selectOption({ label: action.value }, { timeout: 6000 }).catch(async () => el.selectOption(action.value, { timeout: 6000 }));
          break;
        }
        case "clickAt": {
          const { width, height } = this.viewport;
          if (action.x > width || action.y > height) return `(${action.x},${action.y}) is off the screen, which is ${width}×${height}.`;
          await p.mouse.click(action.x, action.y);
          break;
        }
        case "press":
          await p.keyboard.press(action.key);
          break;
        case "scroll":
          await p.mouse.wheel(0, (action.dir === "up" ? -1 : 1) * Math.round(this.viewport.height * 0.8));
          break;
        case "back":
          await p.goBack({ timeout: 15000 }).catch(() => {});
          break;
        default:
          return null;
      }
    } catch (e) {
      return `That didn't seem to work (${String(e.message).split("\n")[0].slice(0, 120)}).`;
    }
    await this.settle();
    const host = new URL(this.page.url()).host;
    if (!this.allowHosts.has(host)) {
      await this.page.goto(before, { waitUntil: "domcontentloaded" }).catch(() => {});
      await this.settle();
      return `That would take you to another site (${host}), which isn't part of this test. You're back where you were.`;
    }
    return null;
  }
}
