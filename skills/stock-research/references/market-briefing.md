# Market Briefing — Daily / Weekly Market Summary

Fast, scannable summary (2–3 minute read) of market action: major indices, sector rotation, notable single-stock movers, macro/Fed developments, earnings watch, and the dominant market theme.

---

## Gotchas

- **Weekends and US market holidays:** When asked for a daily briefing on a non-trading day, cover the most recent completed trading session and state the date explicitly.
- **Pre-market caveat:** Before 9:30 AM ET, quote data reflects prior close or thin extended-hours liquidity — note this clearly.
- **ETF lag:** Sector ETF quotes from `yfinance` can occasionally lag intraday; note the data timestamp/session.

---

## Step 1 — Data Collection

Run these in parallel:

```bash
# Major US index ETFs
python3 scripts/stock-data.py quote SPY
python3 scripts/stock-data.py quote QQQ
python3 scripts/stock-data.py quote IWM
python3 scripts/stock-data.py quote DIA

# S&P 500 sector ETFs
python3 scripts/stock-data.py compare XLK,XLF,XLE,XLV,XLI,XLC,XLY,XLP,XLU,XLRE,XLB
```

Use your agent's web search (or optional `scripts/perplexity.sh search --recent=day ...` / `--recent=week`) for:
- Major market movers today/this week and the catalyst behind each move
- Macro releases, Fed commentary, Treasury yields (10Y), and US dollar trend
- Notable recent and upcoming earnings reports

---

## Step 2 — Synthesize the Briefing

Keep it crisp, numbers-first, and scannable:

1. **Market Snapshot:** Table of major indices (`SPY`, `QQQ`, `IWM`, `DIA`) with price, change, and % change.
2. **Sector Performance & Rotation:** Rank leading vs. lagging sectors and call out clear rotation (e.g., defensives vs. cyclicals, megacap tech vs. small caps).
3. **Notable Movers:** Top 5–10 individual stocks with significant moves and the concrete catalyst for each.
4. **Macro & Fed Watch:** Key economic data, yields, Fed speak, commodities/FX moves that matter.
5. **Earnings Watch:** Notable surprises and high-impact reports coming up.
6. **Theme of the Day / Week:** The dominant narrative (risk-on/risk-off, rate repricing, rotation, earnings quality).
7. **Bottom Line:** 1–2 concise paragraphs separating signal from noise — what actually matters for long-term investors vs. headline churn, and what to watch next.

---

## Output

Produce a single scannable markdown briefing:

```markdown
# Market Briefing — Daily / Weekly (DATE)

## Market Snapshot
| Index | ETF | Price | Change | Change % |
|-------|-----|-------|--------|----------|
| S&P 500 | SPY | $X | +/-$X | +/-X.XX% |
| Nasdaq-100 | QQQ | $X | +/-$X | +/-X.XX% |
| Russell 2000 | IWM | $X | +/-$X | +/-X.XX% |
| Dow 30 | DIA | $X | +/-$X | +/-X.XX% |

## Sector Performance & Rotation
- **Leaders:** <top 2–3 sectors with % moves>
- **Laggards:** <bottom 2–3 sectors with % moves>
- **Rotation read:** <one sentence on where capital is flowing>

## Notable Movers
- **TICKER (+/-X%):** <catalyst in one line>
- **TICKER (+/-X%):** <catalyst in one line>
- ...

## Macro & Fed Watch
- <key data release, yield move, or Fed commentary>
- <secondary macro driver>

## Earnings Watch
- **Reported:** <notable beat/miss and reaction>
- **Upcoming:** <key reports to watch>

## Theme of the Day / Week
<2–3 sentences capturing the dominant market narrative.>

## Bottom Line
<1–2 short paragraphs: what matters for long-term investors, what is noise, and what to watch next.>

> Market data via yfinance. Not financial advice — do your own due diligence.
```
