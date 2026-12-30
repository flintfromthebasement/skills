# Position Plan — Staged Capital Deployment

Turns prior stock research (and optional Mainstreet bottom-up fair-value work) into an actionable, staged entry strategy for a long-term investor (3–5 year minimum horizon): thesis, valuation anchors, catalysts, tranche deployment plan, and sizing context.

**This mode synthesizes prior research into action — it does not redo the research from scratch.**

---

## Gotchas

- **Require prior research first.** Look for prior research files in the current workspace/notes directory or earlier turns in this conversation. If neither standard stock research nor Mainstreet analysis exists for the ticker, stop and tell the user to run standard stock research (and optionally Mainstreet analysis for DCF fair-value math) first — do not fabricate a thesis inline.
- **Always pull a fresh live quote.** Prior research notes may be days or weeks old, and margin-of-safety (MOS) math depends on the current price.
- **Do not invent fair values or comps.** Pull fair-value anchors from prior research (or derive an explicit peer-multiple approximation when only standard research exists) and use real comparable companies from prior research notes or live `stock-data.py compare` output.
- **Honor an "Avoid" verdict.** If prior research concluded `Avoid`, still produce the plan — but Section D becomes "no position; here is what would have to change (price or fundamentals) to reconsider." Never manufacture a bull case the research did not find.

---

## Step 1 — Load Prior Research

Gather all available prior context on the ticker:

1. Check earlier messages in the current conversation for a completed research report or Mainstreet analysis.
2. Search the current workspace or research folder (if any) for saved reports on `TICKER` (e.g. `*-stock-research.md`, `*-mainstreet-analysis.md`).

You need at least one of: a standard stock-research report or a Mainstreet analysis.
- If neither exists, stop and reply:
  > No prior research found for TICKER. Run standard stock research first (and optionally Mainstreet analysis for bottom-up fair-value math), then I can build a staged position plan.
- If only standard research exists, proceed and explicitly note in Section B that the fair-value range is a peer-multiple approximation rather than a bottom-up DCF.

---

## Step 2 — Pull a Live Quote

```bash
python3 scripts/stock-data.py quote TICKER
```

Capture: current price, market cap, day % change, and 52-week range. All MOS math in Section B uses this live price.

---

## Step 3 — Gather Sizing Comparables

For Section E (Sizing Context), compare against 2–4 real comparable names in the same lane (sector, growth/value bucket, market-cap tier):

1. First check any recent research files/notes in the workspace for peers already analyzed.
2. Run a quick live side-by-side comparison if needed:
   ```bash
   python3 scripts/stock-data.py compare TICKER,PEER1,PEER2,PEER3
   ```

Never fabricate comparable tickers or verdicts. If no prior verdicts exist for peers, use live valuation/growth/margin numbers from `compare` and say so.

---

## Step 4 — Build the Plan

Be opinionated — this is an execution plan, not a neutral survey. Every number comes from prior research and live market data.

### MOS Math Reference

- **MOS at current price:** `(fair_value - current_price) / fair_value` (positive = undervalued; negative = trading above fair value)
- **20% MOS entry price:** `fair_value × 0.80`
- **30% MOS entry price:** `fair_value × 0.70`

If a Mainstreet model produced a fair-value range (low–high), use the **midpoint** for MOS math and show the full range as context.

If only standard stock research exists, derive an approximate fair value from `forward EPS × benchmark P/E` (~15 for mature businesses, peer-adjusted for durable growth) and clearly label it as a peer-multiple approximation.

---

## Output

Produce a single tight markdown report (avoid bloating it into a second research report):

```markdown
# TICKER — Position Plan (DATE) | $LIVE_PRICE

## A. Investment Thesis
- **Bull (2–3 sentences):** <synthesized from prior research>
- **Bear (2–3 sentences):** <synthesized from prior research>
- **Verdict:** Strong Buy / Accumulate / Watch / Avoid — at <price level or condition>

## B. Valuation Anchors
- **Current:** $LIVE vs. fair-value range $LOW–$HIGH (midpoint $MID) — source: <Mainstreet DCF / peer-multiple approximation>
- **MOS at current:** X% (negative if trading above fair value)
- **20% MOS entry:** $PRICE
- **30% MOS entry:** $PRICE

## C. Catalysts & Watch Items
- **Re-rate catalysts:**
  - <event 1 — date if known>
  - <event 2>
- **Confirm thesis if:** <specific metric or milestone>
- **Invalidate thesis if:** <specific metric or breakdown>

## D. Capital Deployment
- **Initial tranche today:** X% of intended allocation — <one-sentence rationale>
- **Add trigger:** <price level(s) or confirming event>
- **Full position:** <conditions required to scale to 100% of target size>
- **Stop / invalidation:** <thesis-break price level or fundamental trigger>
- **Time horizon:** <6mo trade / 1–2yr hold / 3–5yr compounder>

## E. Sizing Context
- **Comparable names in the same lane:** <Ticker A — key metric/verdict>, <Ticker B — key metric/verdict>, <Ticker C — key metric/verdict>
- **Role in portfolio:** Core / Satellite / Watch-list — <why>
- **Better risk/reward in the same lane:** <name + one-sentence reason, or "none of the comps look better right now">

> Not financial advice. This is an AI research tool — do your own due diligence.
```
