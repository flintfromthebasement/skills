---
name: fresh-eyes
description: User-test your own work with a naive model before a person sees it. A small fresh model gets a persona and a reason to be there, then the work is drip-fed one piece at a time (paragraphs, video chunks, slides, or app screens it clicks through) while it thinks aloud, predicts, and asks questions; you compare that with what you meant it to understand. Use on stories, posts, scripts, videos, ads, decks, docs, landing pages, web apps and games, whenever you'd ask "will a person get this?", before calling a draft, cut, or screen done, or when someone says "run fresh eyes", "user test this", "cold read", "alpha read", or "playtest this".
---

# fresh-eyes

You made the thing, so you can't see it the way a newcomer does: you know the script, the intent, and the code. This skill brings in someone who doesn't. It's a Krug-style usability session (think aloud, don't help, ask the questions at the right moments, fix the worst three problems) run against a small model that only ever sees what a real audience would see, in the order they'd see it.

Read `references/method.md` once before your first run. It covers why this works, the moderator rules, how to read the tester's questions, and how to fix things inside the work.

## The workflow

### 1. Write down what you meant, before the run

Write two short files in the session's working folder. **The tester never sees them.**

- `intent.md`: for each section, part, or screen, what the audience should **know**, **feel**, and **wonder** at that point. List the questions you *want* open (and where they pay off) and the ones that should never come up. For apps, list the tasks, what success looks like, and what you expect the user to notice first on each key screen.
- `predictions.md`: three to five places you expect the tester to stumble, and why. This is the theory-of-mind step on purpose. Afterwards you'll see where you modeled people well and where you didn't.

If you can't write `intent.md`, you don't know what the work is supposed to do yet. Stop and work that out first.

Write it from **the exact version you're testing**, not the script or the plan. A cut that drifted from its script will make every finding look like a misread.

### 2. Pick the tester

- **Avatar:** who they are and why they're here, in the second person, about a paragraph. Use the project's own persona when there is one, otherwise start from `avatars/` (`alpha-reader`, `casual-viewer`, `first-time-user`, `playtester`, `busy-site-owner`). Give them a life, a reason to be here, and a human's patience. No expertise they wouldn't have, and none they *would* lack: **match the real audience**. A developer newsletter read by a pharmacist "fails" on jargon its readers know. When the audience is narrow, write the avatar to a file and pass its path to `--avatar`, and run a second, broader avatar only if outsiders matter.
- **Reason / task:** "A friend sent this in a group chat," "You want to add your first course," "Process the new leads from this week." For apps, give real tasks, not "what do you think of it."
- **Depth:** `quick` before you call anything done (for writing, transcript and video it's a one-shot read: the whole piece, then the debrief; apps and images still go screen by screen); `standard` (drip-fed in 10–15 parts, summary checks, full debrief) before showing a person; `deep` (20–30 parts, several `--avatar`s in parallel, both video lanes) before anything public, **plus** one `--oneshot` run, because each catches things the other misses (see Evals).

### 3. Run it

The runner is `scripts/fresh-eyes.mjs` in this skill's folder (Node 20+, no npm install for text or video). Each run writes `session.json` and `transcript.md` to `~/fresh-eyes-sessions/<name>/<timestamp>/` (or `--out`). Pass `--intent` and `--predictions` so they're filed with the session. `--oneshot` hands over the whole piece in one turn and goes straight to the debrief: a cheaper read with no sense of order, also useful as a baseline. Add `--dry-run` to see the split and the tester's system prompt without calling a model.

```bash
FE=<this skill's folder>/scripts/fresh-eyes.mjs

# Writing: one paragraph group at a time
node $FE run --mode writing --input story.md --avatar alpha-reader \
  --title "The Lamplighter's Debt" --intent intent.md --predictions predictions.md

# Video: chunks snapped to scene cuts; Gemini watches and listens; a transcript lane runs alongside when speech is dense
node $FE run --mode video --input cut-v3.mp4 --avatar casual-viewer \
  --reason "A friend sent this link: 'watch this, it's 2 minutes'." --lanes video,transcript

# Just the words (podcast, VO script, subtitles)
node $FE run --mode transcript --input episode.srt

# Slides, storyboards, comics, an email sequence as images
node $FE run --mode images --input deck-export/ --avatar first-time-user

# App: screenshots only, the tester names what it would click by its visible text
node $FE run --mode app --url https://staging.example.com/wp-admin/admin.php?page=crm --avatar first-time-user \
  --task "You've got new leads from this week's webinar. Work through them and decide who to follow up with." \
  --storage-state ~/.cache/fresh-eyes/crm-login.json --http-auth-env STAGING_BASIC_AUTH \
  --block "primary domain" --block "Delete" --block "Log Out"

# Afterwards: answer their open questions and see whether your answer would have satisfied them
node $FE followup ~/fresh-eyes-sessions/story/<ts> "The roof is where the gulls nest. Does that change anything for you?"
```

Testers run in parallel when there are several. Run sessions in the background; a 2-minute video at standard takes about 3 minutes, and an app task takes about 10 seconds per step.

**Models.** Text, images and apps use `claude -p --model haiku` from an empty folder with no tools, no settings, no MCP servers and a custom system prompt. That runs on your own Claude login, so no API key is needed, and the tester can't read files or inherit CLAUDE.md or memory. Use `--model sonnet` only when Haiku can't follow the format. The video lane uses Gemini Flash (`GEMINI_API_KEY` in the environment or `~/.env`) because it hears the soundtrack. Without a key it falls back to still frames plus subtitles and says so. `--provider gemini` gives you a cross-family tester for text too.

**App mode setup.** Run `bash scripts/setup.sh` once (about 190 MB into `~/.cache/fresh-eyes`). **Only point it at local, staging, or demo sites**: the tester really clicks, types, and submits. Navigation is held to the start host (add others with `--allow-host`). For logged-in pages, save a Playwright storage state yourself and pass `--storage-state` (on WordPress, minting auth cookies for a test admin with `wp eval` beats scripting the login form; keep the file mode 600 and destroy the session afterwards). A site behind HTTP basic auth takes `--http-auth-env NAME`, where NAME holds `user:pass` in the environment or `~/.env`. Never put credentials in a task or avatar.

**Fence off what the tester mustn't press.** Staging admin screens carry buttons with real side effects (reactivate services, delete, send). Every `--block TEXT` (case-insensitive substring) refuses clicks on matching labels and tells the tester it's switched off. Look at the first screenshot yourself before a long run.

**How clicking works.** The tester names a button by its visible text; `click "Buy" on the Gold card` (or `click "Buy" (Gold)`) picks between duplicates, and a duplicate that's alone on screen is taken as meant. Buttons drawn inside a canvas game have no text to find, so the tester is told to use `click at X,Y` (pixels from the screenshot's top-left).

### 4. Synthesize: you do this part

Read `transcript.md` next to `intent.md` and `predictions.md`. The transcript has per-part interest, clarity and stay-or-quit, the first point where the tester would have quit, every question in order, and the full turn-by-turn record.

**Rule out the harness first.** Before you report "the buttons don't work," "it bought the wrong card," or "the page never changed," read the moderator notes for that turn and look at the screenshot. A failed click, an ambiguous label, a canvas menu or a login wall will show up as tester frustration that the work didn't cause. In the first week the harness caused three of these on its own (duplicate shop buttons, a canvas menu, a hidden duplicate link). Fix the harness and rerun; don't report them.

**Evidence rule:** every finding in your report cites the turn it came from and quotes the tester word for word. If you can't point at a turn, it's your opinion, not a finding; leave it out or label it as yours.

1. **Sort every question** (method.md has the table): planted and paid, planted and unpaid, open by design, confusion, misread. Misreads come from the summary checks, predictions, and the one-line debrief. Compare them with `intent.md` line by line.
2. **Read the curve, but only to find places to look.** Model scores are coarse: they catch "lost here" but not fine differences in tension, so never report "interest averaged 3.4" as a grade. A clarity dip that recovers is a plant working. A dip that never recovers is a hole. Interest falling while clarity holds means slow; both falling means lost. The first `STAY: quit` is the most important single moment in the transcript.
3. **Video with two lanes:** if the transcript reader got a beat and the watcher didn't, it's delivery (mix, pacing, a shot fighting the line). If neither got it, it's the script. If the watcher got it and the reader didn't, the picture is carrying it, which is fine.
4. **Check your predictions.** Which stumbles did you call, which did you miss, and which never happened? If you missed something big, store it as a lesson.
5. **Write the report** (`REPORT.md` in the session folder):
   - **Top 3 problems**, most serious first. For each: where, what the tester said (quote it), what we intended, and the **least-you-can-do fix inside the work**.
   - What's working (the plants that paid off and the moments that landed), so a fix doesn't break them.
   - Prediction scorecard (called / missed / false alarm).
   - Anything you'd want a human tester to check, because model testers are weak there (overload, fatigue, humor, taste).

### Fix rules

- **Fix inside the medium.** A line of dialogue, an earlier plant, a shot, a held beat, a renamed label, something removed. Never a banner, a caption explaining the joke, a "Note to reader," a recap paragraph, or a tooltip on a screen that should have been simpler. "Make sure they know X" means find the natural moment where X would come up.
- **Least you can do.** Tweak before redesign. Remove before add.
- **Don't fix what's working** to chase a 5/5 interest score. Some confusion is the point; the intent map says which.
- **Retest with a fresh tester** after a fix, never the same session. A tester who saw version 1 knows too much.

## Output to the person

Lead with the top three problems and their fixes, then the link or path to `REPORT.md` and `transcript.md`. Quote the tester; their exact words ("didn't know if someone was living on top of the tram or what") persuade better than a summary. Say which model played the tester and that it's a stand-in, not a person.

## Evals

`evals/run-eval.mjs` runs the planted-flaw set in `evals/flaws.json` (a short story, a how-to guide, and The Last Tram) through drip-feed and `--oneshot`, then has a judge model grade each transcript from the tester's words only. Re-run it after changing prompts, probes, or default models: `node evals/run-eval.mjs --reps 2` (about 15 minutes; writes `RESULTS.md`). Add a piece whenever a human catches something fresh-eyes missed.

First run (2026-12-30, Haiku testers, Gemini Flash for video, Fable judge, 2 reps; `evals/RESULTS-2026-12-30.md`): drip found 16/18 planted problems, one-shot 15/18, so drip-feeding doesn't catch many more. Drip alone caught the character who's never introduced (2/2 vs 0/2: once you've seen the whole piece you smooth over a confusing moment), placed problems more precisely, and raised 2–3× more additional issues. One-shot was better at spotting the unearned twist (2/2 vs 1/2) and cost about a tenth of the tokens for text. Hence `quick` = one-shot, `standard` = drip, and `deep` = both.
