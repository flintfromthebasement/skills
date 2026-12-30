# stock-research

One unified, portable investing toolkit for long-term investors (3–5 year horizon). Seven structured modes sharing live `yfinance` data and a local, zero-auth 1240×1001 technical chart renderer.

## Modes

| Mode | File | What it does |
|------|------|--------------|
| **Standard Stock Research** | [`SKILL.md`](SKILL.md) | Four-question quality + valuation framework, annotated 1yr/3yr/5yr technical charts, peer table → buy/watch/avoid verdict |
| **Mainstreet Bottom-Up** | [`references/mainstreet-analysis.md`](references/mainstreet-analysis.md) | Unit-economics build → discounted fair value → margin-of-safety entry for monopolies & novel markets |
| **Position Plan** | [`references/position-plan.md`](references/position-plan.md) | Turns prior research + live quote into a staged tranche deployment plan with MOS anchors & sizing context |
| **Earnings Review** | [`references/earnings-review.md`](references/earnings-review.md) | Post-earnings report: actuals vs. estimates, guidance, call takeaways, market reaction, thesis impact |
| **Sector Thesis** | [`references/sector-thesis.md`](references/sector-thesis.md) | Top-down industry thesis: demand/supply dynamics, competitive moats, peer comparison, risks |
| **Portfolio Review** | [`references/portfolio-review.md`](references/portfolio-review.md) | Concentration, sector exposure, correlation risk, and rebalancing ideas (percentage-based by default) |
| **Market Briefing** | [`references/market-briefing.md`](references/market-briefing.md) | Scannable daily/weekly summary: indices, sector rotation, movers, macro/Fed, earnings watch |

## What's Bundled

| File | What it is | Needs |
|------|------------|-------|
| `scripts/stock-data.py` | Live `quote`, `fundamentals`, `earnings`, `analysts`, `compare`, `sector`, and `options` via **yfinance** (strict `--json` with `NaN` sanitized to `null`) | `python3`, `yfinance` |
| `scripts/render_chart.py` | Local, zero-auth 1240×1001 SharpCharts-style PNG renderer (RSI(14), log candles, MA(50)/MA(200)/optional MA(10), volume, MACD(12,26,9), swing callouts, and blue/red S/R lines with inline price pills) | `python3`, `yfinance`, `pandas`, `numpy`, `Pillow>=10.1` |
| `scripts/chart-urls.mjs` | Optional clickable URL helper (StockCharts + Finviz + interactive workbench links; no image fetch, no auth) | `node` (optional) |
| `scripts/ticker-overrides.json` | Standard-to-chart symbol mapping (e.g., `BTC` → `$BTCUSD`) | — |
| `scripts/perplexity.sh` | Optional live web/news/catalyst search (`PERPLEXITY_API_KEY` from env) | `curl`, `jq`, `PERPLEXITY_API_KEY` |
| `scripts/setup.sh` | Idempotent installer with install receipt (zero npm deps) | `python3` |

No API keys are required for quotes, fundamentals, earnings numbers, analyst targets, options chains, or annotated 1yr/3yr/5yr PNG charts. Set `PERPLEXITY_API_KEY` in the environment for `scripts/perplexity.sh` when your agent harness doesn't have built-in web search.

## Quick Start

```bash
bash scripts/setup.sh

python3 scripts/stock-data.py fundamentals DOCN
python3 scripts/stock-data.py options DOCN --moneyness=near
python3 scripts/render_chart.py DOCN --yr=1 --support=65,72 --resistance=92,115 --out=docn-1yr.png
python3 scripts/render_chart.py DOCN --yr=3 --support=65,72 --resistance=92,115 --out=docn-3yr.png
python3 scripts/render_chart.py DOCN --yr=5 --support=65,72 --resistance=92,115 --out=docn-5yr.png
```

Then follow the mode routing table in [`SKILL.md`](SKILL.md).

> Not financial advice. This is an AI research tool — do your own due diligence.
