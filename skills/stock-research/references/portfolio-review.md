# Portfolio Review — Concentration, Exposure, Risk & Rebalancing

Holistic review of a stock portfolio: holdings snapshot, concentration and sector exposure, correlation risk, valuation/macro vulnerabilities, strengths, weaknesses, and concrete rebalancing ideas.

---

## Gotchas & Privacy Habit

- **Work in weights/percentages by default.** Never ask for or volunteer exact dollar figures, share counts, or total account balances unless the user explicitly provides them and asks for dollar math. Keep analysis in `%` weights so outputs stay private and safe to share.
- **Require holdings input.** If the user did not supply tickers (and optional weights like `NVDA:30,AAPL:25,GOOGL:20,AMZN:15,TSM:10`), ask for them before running analysis. If tickers are given without weights, assume equal weight and state that assumption clearly.
- **Handle unavailable tickers gracefully.** `stock-data.py` may fail on delisted, private, or micro-cap symbols. Note and skip them rather than aborting the review.
- **Small portfolios.** Correlation analysis requires at least 3 holdings to be meaningful — note and skip it for 1–2 stock portfolios.

---

## Step 1 — Data Collection

Run these in parallel across the user's holdings:

```bash
python3 scripts/stock-data.py compare      TICKER1,TICKER2,TICKER3,...
python3 scripts/stock-data.py fundamentals TICKER   # per holding
python3 scripts/stock-data.py analysts     TICKER   # per holding
```

Use your agent's web search (or optional `scripts/perplexity.sh search --recent=week "stock market outlook risk factors"`) for current macro risk factors (rates, credit, sector rotations, earnings backdrop).

---

## Step 2 — Portfolio Analysis

1. **Holdings Overview:** Clean table of Ticker, Weight (%), Price, Market Cap, Sector, Forward P/E, Revenue Growth, and Consensus.
2. **Concentration Analysis:** Largest single position %, top-3 combined %, and whether that concentration looks intentional and justified by quality/moat.
3. **Sector Exposure:** Text-based percentage breakdown by sector; highlight heavy tilts and whether they look deliberate.
4. **Correlation Risk:** Identify clusters of holdings driven by the same underlying factor (e.g., AI capex, interest rates, consumer discretionary, single supply chain). High correlation reduces real diversification.
5. **Risk Assessment:**
   - Valuation risk (stretched multiples)
   - Growth dependency (how much value assumes sustained high growth)
   - Macro sensitivity (rising rates, recession, FX/dollar, tariffs)
   - Single-stock risk (any position large enough to materially impair the portfolio)
6. **Strengths & Weaknesses:** Direct, candid assessment — no fluff.
7. **Rebalancing Suggestions:** Categorize holdings into **Trim**, **Add**, **Hold**, and **Watch** with specific rationale.
8. **Missing Exposure:** Note meaningful gaps (defensive cash-flow compounders, non-US, small/mid-cap, fixed income/cash buffer) if relevant to the investor's goals.

---

## Output

Produce a single portable markdown report (percentages only unless the user explicitly requested dollar figures):

```markdown
# Portfolio Review (DATE)

## Holdings Overview
| Ticker | Weight | Price | Mkt Cap | Sector | Fwd P/E | Rev Growth | Consensus |
|--------|--------|-------|---------|--------|---------|------------|-----------|
| ... | X% | $X | $XB | ... | X.Xx | X.X% | ... |

## Concentration Analysis
- **Largest holding:** TICKER (X%)
- **Top 3 combined:** X%
- **Assessment:** <Concentrated vs. diversified; intentional and justified or risky?>

## Sector Exposure
- <Sector A>: X% (TICKER1, TICKER2)
- <Sector B>: X% (TICKER3)
- <Assessment of tilts>

## Correlation Risk
<Which positions move on the same macro or thematic drivers, and what that means in a drawdown.>

## Risk Assessment
- **Valuation risk:** <specific holdings at stretched multiples>
- **Growth dependency:** <exposure to high-growth expectations>
- **Macro sensitivity:** <rates, recession, tariffs, dollar>
- **Single-stock risk:** <positions large enough to hurt materially>

## Strengths
- <strength 1>
- <strength 2>

## Weaknesses
- <weakness 1>
- <weakness 2>

## Rebalancing Suggestions
- **Trim:** <overweight or stretched positions + why>
- **Add:** <underweight quality names or missing exposure + why>
- **Hold:** <well-sized, well-valued core holdings>
- **Watch:** <positions near earnings, valuation, or thesis inflection points>

## Missing Exposure
<Notable portfolio blind spots — international, defensive, small/mid-cap, cash/fixed income.>

> Not financial advice. This is an AI research tool — do your own due diligence.
```
