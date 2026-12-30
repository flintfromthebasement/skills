---
name: stock-research
description: Complete long-term investing toolkit for agents — live fundamentals, quotes, earnings, analyst consensus, peer/sector tables, and options chains via yfinance (no API key), local zero-auth 1240x1001 annotated technical charts (render_chart.py — RSI, log candles, 50/200 DMA, volume, MACD, support/resistance lines), optional Perplexity web/news search, and seven structured workflows (Standard Stock Research, Mainstreet bottom-up DCF, Position Plan, Earnings Review, Sector Thesis, Portfolio Review, and Market Briefing). Use whenever asked to research or analyze a ticker, run TA/charts, model bottom-up fair value, build a staged entry plan, review earnings, analyze a sector, review a portfolio, or produce a market briefing.
---

# Stock Research & Investing Toolkit

One portable research toolkit for **long-term investors** (3–5 year minimum horizon) — not day-traders. The edge assumed throughout is patience: accumulating shares of durable businesses at sensible prices and riding out volatility.

The bundled scripts deliver live market data and pixel-crisp local PNG charts with zero API keys; the calling agent does the synthesis and judgment.

## Mode Routing

Pick the mode that matches the user's request. Every mode shares the same data and chart tools (`scripts/stock-data.py`, `scripts/render_chart.py`, and web search / optional `scripts/perplexity.sh`).

| Mode | When to Use | Reference |
|------|-------------|-----------|
| **Standard Stock Research** | "research TICKER", "analyze TICKER", "is TICKER a buy?", "TA / charts on TICKER", peer comparison | This file (`SKILL.md`) |
| **Mainstreet Bottom-Up** | Monopolies, platform leaders, or brand-new markets where P/E and P/S benchmarks mislead ("mainstreet TICKER", "bottom-up valuation", "unit economics") | [`references/mainstreet-analysis.md`](references/mainstreet-analysis.md) |
| **Position Plan** | Turn prior stock research (and optional Mainstreet fair value) into a staged capital deployment plan ("position plan TICKER", "how do I play TICKER", "entry plan") | [`references/position-plan.md`](references/position-plan.md) |
| **Earnings Review** | Post-earnings breakdown — reported vs. estimates, guidance, call takeaways, market reaction, thesis impact ("earnings review TICKER", "how did TICKER earnings go") | [`references/earnings-review.md`](references/earnings-review.md) |
| **Sector Thesis** | Top-down industry analysis — demand/supply dynamics, key players, comparative table, risks ("sector thesis SECTOR", "research the SECTOR sector") | [`references/sector-thesis.md`](references/sector-thesis.md) |
| **Portfolio Review** | Concentration, sector exposure, correlation risk, and rebalancing ideas ("review my portfolio", "check my positions") — works in `%` weights by default | [`references/portfolio-review.md`](references/portfolio-review.md) |
| **Market Briefing** | Daily or weekly market snapshot — major indices, sector rotation, movers, macro/Fed, earnings watch ("market briefing", "what happened in the market") | [`references/market-briefing.md`](references/market-briefing.md) |

---

## Setup

```bash
bash scripts/setup.sh
```

Verifies `python3`, ensures `yfinance`, `pandas`, `numpy`, and `Pillow>=10.1` are installed, and smoke-tests the scripts. Zero npm packages are required (Node is only needed if you also use the optional `scripts/chart-urls.mjs` link helper).

### Environment Variables (Optional)

- `PERPLEXITY_API_KEY` — optional key read strictly from the environment for `scripts/perplexity.sh` (live news, earnings reactions, dated catalysts, management track record, and sector trends).
  - Quotes, fundamentals, earnings numbers, analyst consensus, options chains, and **1yr/3yr/5yr annotated PNG charts (`render_chart.py`) all work completely keyless**.
  - **When live web search is missing:** if your agent harness does not provide a built-in web search tool AND `PERPLEXITY_API_KEY` is not set in the environment, **never fabricate recent news, earnings commentary, or dated catalysts from training memory**. Run the keyless data + annotated chart pipeline (or report what you can verify directly), explicitly flag that live web/news research requires `PERPLEXITY_API_KEY`, and **ask the user to provide `PERPLEXITY_API_KEY` in the environment** so you can complete full news and catalyst research.

---

## The Core Framework (Standard Mode)

Four questions, in order. The first three decide quality and price; the fourth keeps you honest about your edge.

1. **Is this an exceptional company?** Durable moat (network effects, switching costs, cost advantage, brand, IP), growing/stable revenue, no structural threat (disruption, commoditization, regulation, patent cliff).
2. **Is management good?** Capital allocation track record, guidance accuracy, insider alignment, no dilution/empire-building red flags.
3. **Is it on sale?** Default benchmarks for a *mature* company: P/E ~15, P/S ~2x. High, durable growth justifies a higher multiple — say why. Compare to the stock's own history and to peers.
4. **Is it in your circle of competence?** Do you have real domain knowledge here, or are you guessing? Outside-your-lane plays deserve small positions at most. *(Customize this to the investor's own expertise.)*

---

## Part 1 — Data Collection

Run these in parallel where your harness allows. All commands use `yfinance` with **no API key**:

```bash
python3 scripts/stock-data.py quote        TICKER               # price, change, 52w range, volume
python3 scripts/stock-data.py fundamentals TICKER               # P/E, P/S, EV/EBITDA, margins, FCF, debt
python3 scripts/stock-data.py earnings     TICKER               # recent + upcoming earnings, EPS surprises
python3 scripts/stock-data.py analysts     TICKER               # ratings, price targets, upgrades/downgrades
python3 scripts/stock-data.py compare      TICKER,PEER1,PEER2   # side-by-side peer comparison table
python3 scripts/stock-data.py sector       "semiconductors"     # preset sector peer table
python3 scripts/stock-data.py options      TICKER               # options chain (IV, OI, volume, strikes)
```

**Options subcommand flags:**
- `--expiry=YYYY-MM-DD` — specific expiry date (defaults to the nearest active expiry; automatically skips today's expiry after 4:00 PM ET)
- `--moneyness=near|wide|all` — strike filter: `near` (±10%), `wide` (±15%, default), `all` (full chain)
- `--type=calls|puts|both` — option side (default: `both`)

Add `--json` before the subcommand (`python3 scripts/stock-data.py --json quote TICKER`) for strict RFC 8259 JSON (`NaN`/`Infinity` values are sanitized to `null`).

**News, earnings reactions & catalysts:**
- If `PERPLEXITY_API_KEY` is set: run `bash scripts/perplexity.sh search --recent=week "TICKER stock news earnings catalysts"` (and a second query for management track record / competitive moat if needed).
- Otherwise use your harness's native web search tool.
- If neither a native web search tool nor `PERPLEXITY_API_KEY` is available: **do not guess or invent recent news** — explicitly tell the user that `PERPLEXITY_API_KEY` is not set and ask them to add `PERPLEXITY_API_KEY` to the environment for live news/catalyst research (while still delivering all keyless `stock-data.py` metrics and local `render_chart.py` charts).

**Gotchas:**
- `stock-data.py` can occasionally return stale/empty fields from Yahoo Finance. If a quote shows `$0` or fundamentals come back blank, re-run the command once.
- Cross-check analyst price targets against live fundamentals — never trust a single web snippet.
- If no peers are supplied, pick 2–3 real public competitors; never fabricate tickers.

---

## Part 2 — Local Annotated Technical Charts (`render_chart.py`)

`scripts/render_chart.py` renders crisp **1240×1001 SharpCharts-style PNGs locally** from Yahoo Finance data using pure Pillow + numpy + pandas — **zero login, zero browser, zero API key**.

Every chart includes:
- Full quote header (OHLC, 52-week range, % off high, avg volume, market cap, P/E, EPS, last/next earnings)
- **RSI(14)** top panel (Wilder smoothing, 30/70 shading)
- **Log-scale daily candlesticks** with **MA(50)** (blue) and **MA(200)** (red), swing high/low callouts, and volume histogram
- **MACD(12,26,9)** bottom panel (MACD line, signal line, histogram)
- Optional **support** (blue dashed + inline price pill) and **resistance** (red dashed + inline price pill) horizontal levels

### Two-Pass Chart Workflow (Default: 1yr, 3yr, and 5yr)

#### Pass 1 — Render plain charts for visual inspection

```bash
python3 scripts/render_chart.py TICKER --yr=1 --json --out=charts/TICKER-1yr-plain.png
python3 scripts/render_chart.py TICKER --yr=3 --json --out=charts/TICKER-3yr-plain.png
```

Inspect both PNGs (with your image reader if supported) and read the exact indicators printed in `--json` (`close`, `rsi14`, `ma`, `macd`, `callouts`).

**Reading the chart (think like an accumulator, not a day-trader):**
1. **Trend (Three MAs):** 10-day (short-term, or pass `--style=10dma`), 50-day (medium-term), 200-day (long-term).
   - Above 50 + 200 DMA → uptrend (buying into strength).
   - Below 50 DMA, above 200 DMA → medium-term pullback in a long-term uptrend (often attractive accumulation territory).
   - Below both → downtrend (thesis may still hold, but size down).
   - Note whether price is bouncing off the 200 DMA (bullish), grinding underneath it (bearish), or deeply extended below it (oversold / opportunity).
2. **Support & Resistance (Role Reversal Rule):** Current price position defines the role — a level **below** current price is **support**, a level **above** current price is **resistance**. A months-long support floor flips to overhead resistance the moment price closes under it. Look for consolidation zones, prior swing highs/lows (3+ touches = significant), volume confirmation, gaps, and round numbers.
   - Identify **3–5 specific price levels** and what role each plays now.
   - Pick the most actionable **1–2 support levels** (below current price → blue lines) and **1–2 resistance levels** (above current price → red lines) for annotation.
3. **Moving Averages as Dynamic S/R:** Note whether the 50 or 200 DMA is acting as active floor or ceiling.
4. **Momentum:** RSI oversold (<30), overbought (>70), or neutral; MACD direction and any recent crossover.

#### Pass 2 — Render annotated 1yr, 3yr, and 5yr PNG charts

```bash
python3 scripts/render_chart.py TICKER --yr=1 --support=S1,S2 --resistance=R1,R2 --out=charts/TICKER-1yr-annotated.png
python3 scripts/render_chart.py TICKER --yr=3 --support=S1,S2 --resistance=R1,R2 --out=charts/TICKER-3yr-annotated.png
python3 scripts/render_chart.py TICKER --yr=5 --support=S1,S2 --resistance=R1,R2 --out=charts/TICKER-5yr-annotated.png
```

**Options & edge cases:**
- **Recent IPOs:** If a stock has <5 years of history, `render_chart.py` renders all available bars inside the window; for very recent IPOs (<1 year), use `--mn=3` or `--mn=6` (e.g., `python3 scripts/render_chart.py NEWIPO --mn=6 --support=... --resistance=...`).
- **10-day MA:** Pass `--style=10dma` to add a green MA(10) line alongside MA(50) and MA(200).
- **Historical snapshots:** Pass `--as-of=YYYY-MM-DD` to reproduce a chart as of a past date (dividend-adjusted and re-anchored to that day's close).
- **Crypto / index symbols:** `BTC`, `ETH`, `SOL`, `$SPX`, `$NDX`, `$VIX`, and entries in `scripts/ticker-overrides.json` resolve automatically.
- **Verify outputs:** Confirm every annotated PNG exists and is non-zero before citing it in the report (and remove the temporary plain PNGs if you only want to keep the annotated charts).

#### Optional Clickable Web Links (`chart-urls.mjs`)

If the user also wants clickable browser URLs (StockCharts + Finviz + interactive workbench) without downloading images:

```bash
node scripts/chart-urls.mjs TICKER --yr=1,3,5
```

---

## Part 3 — Fundamental Research

Work the four questions using Part 1 data plus recent news/filings. Land an explicit verdict for each:

- **Exceptional company?** Strong / OK / Weak / Uncertain — core business in plain English, moat durability, structural threats, revenue trend.
- **Good management?** Strong / OK / Weak / Unknown — capital allocation track record, guidance honesty, insider alignment, dilution/empire-building red flags.
- **On sale?** Cheap / Fair / Expensive — P/E vs. ~15 baseline, P/S vs. ~2x baseline, vs. own history and peers; if sold off, is the thesis broken or is it an overreaction?
- **In your lane?** High / Medium / Low conviction — honest read on domain edge.

Then add:
- **Catalysts (next 12–18 months):** specific dated events (launches, earnings inflections, regulatory decisions).
- **Risks:** what breaks the thesis, ranked by probability × impact.
- **The 3–5 Year Thesis:** one crisp paragraph — if you are right, where is this company in 3–5 years, and what has to be true?

---

## Output Format (Standard Mode)

Produce a single portable markdown report (no chat-platform-specific markup):

```markdown
# TICKER — Stock Research (DATE)

## Technical Read
- Charts: `charts/TICKER-1yr-annotated.png` · `charts/TICKER-3yr-annotated.png` · `charts/TICKER-5yr-annotated.png`
- Price: $X | Mkt Cap: $X | Rev: $X (P/S X) | Net Income: $X (P/E X)
- Trend: short [up/down] · medium [up/down] · long [up/down]
- 200-day MA: [above $X — floor] / [below $X — accumulation territory, X% extended]
- Key levels: $X (support/resistance — role), $Y (...), $Z (...)   ← 3–5 levels
- Momentum: RSI X (state); MACD (state)
- Where I'd look to add: $X, $Y, $Z — (prior consolidation / 200-day / prior support)
- Setup: <2–3 sentences synthesizing trend, range position, and what to watch>

## Research Brief
- **3–5yr Verdict:** Strong Buy / Accumulate / Watch / Avoid
- **Company:** [Strong/OK/Weak/Uncertain] — <one line on moat and business quality>
- **Management:** [Strong/OK/Weak/Unknown] — <one line>
- **Valuation:** [Cheap/Fair/Expensive] — P/E X (benchmark ~15), P/S X (benchmark ~2x)
- **Trend:** [Uptrend/Pullback/Downtrend] — price vs. 50-day ($X) and 200-day ($X)
- **In your lane:** [High/Medium/Low conviction] — <one line on domain edge>
- **Thesis (3–5yr):** <2–3 sentences>
- **Catalysts:** <top 1–2 dated events>
- **Main risk:** <the thing most likely to break the thesis>

## Peer Comparison
<table from stock-data.py compare, or omit if no clean peers>

## Bottom Line
<3–5 sentences synthesizing charts + fundamentals. Good company at a bad price,
bad company at a good price, or something worth accumulating now? What is the
single most important thing to watch?>

> Not financial advice. This is an AI research tool — do your own due diligence.
```

Always include the disclaimer on substantive output.

---

## Tool Routing

| Need | Tool |
|------|------|
| Current price, volume, 52w range | `python3 scripts/stock-data.py quote TICKER` |
| Valuation, margins, financials | `python3 scripts/stock-data.py fundamentals TICKER` |
| Earnings history & estimates | `python3 scripts/stock-data.py earnings TICKER` |
| Analyst consensus & price targets | `python3 scripts/stock-data.py analysts TICKER` |
| Compare multiple stocks | `python3 scripts/stock-data.py compare T1,T2,T3` |
| Sector peer table | `python3 scripts/stock-data.py sector "SECTOR"` |
| Options chain (IV, OI, volume) | `python3 scripts/stock-data.py options TICKER` |
| Annotated 1yr/3yr/5yr PNG charts (local, zero auth) | `python3 scripts/render_chart.py TICKER --yr=1 --support=... --resistance=...` |
| Optional clickable web chart links | `node scripts/chart-urls.mjs TICKER --yr=1,3,5` |
| Recent news / earnings / catalysts / macro | Your agent's web search or `bash scripts/perplexity.sh search --recent=week "..."` (`PERPLEXITY_API_KEY`) |

---

## Uninstall

This skill writes no state outside its folder except the install receipt and Python packages. To remove:

```bash
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/stock-research/.installed"
pip uninstall yfinance pandas numpy Pillow   # only if nothing else needs them
```
