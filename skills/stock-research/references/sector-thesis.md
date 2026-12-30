# Sector Thesis — Top-Down Industry Research

Top-down investment thesis for a sector or industry: market structure, demand and supply dynamics, competitive moats, side-by-side comparison of top players, sector-wide risks, and how to play the space.

---

## Gotchas

- **Narrow overly broad sectors.** If the requested sector is vague or sprawling (e.g., "AI" or "healthcare"), narrow it to a concrete investable sub-sector (e.g., "AI data-center networking" or "GLP-1 biopharma") and state why.
- **Skip missing tickers cleanly.** `stock-data.py` may lack data for certain symbols or foreign listings. Skip unavailable tickers and note the gap rather than guessing fundamentals.
- **Flag ADR / OTC risk profiles.** Exclude foreign ADRs or OTC stocks from the main comparison unless the user asks for them (or clearly call out their distinct regulatory/liquidity risks).

---

## Step 1 — Data Collection

1. Pull the preset sector peer table (or pass your own curated list with `compare`):
   ```bash
   python3 scripts/stock-data.py sector "SECTOR"
   # or, for a custom sub-sector basket:
   python3 scripts/stock-data.py compare TICKER1,TICKER2,TICKER3,TICKER4,TICKER5
   ```
2. Pull full fundamentals on the top 4–5 names in the sector:
   ```bash
   python3 scripts/stock-data.py fundamentals TICKER
   ```
3. Use your agent's web search (or optional `scripts/perplexity.sh`) for:
   - Industry outlook, TAM, and expected CAGR
   - Secular vs. cyclical demand drivers
   - Supply-chain bottlenecks, competitive dynamics, and barriers to entry
   - Sector-wide headwinds (regulation, macro sensitivity, disruption, valuation)
4. Check the workspace/conversation for any prior sector or peer research to build on.

---

## Step 2 — Build the Sector Thesis

Work through seven areas:

1. **Sector Overview:** Plain-English definition, key sub-segments, TAM, and growth rate.
2. **Demand Drivers:** Secular tailwinds vs. cyclical waves, and how durable each driver is.
3. **Supply & Competition:** Value-chain structure, key players, pricing power, switching costs, and barriers to entry.
4. **Comparative Analysis:** Side-by-side table of top players (valuation, growth, margins, balance sheet), plus explicit calls for **Best Value**, **Best Growth**, **Best Quality**, and **Avoid**.
5. **Sector-Level Risks:** Regulatory, macro/rate sensitivity, technology disruption, and valuation/cycle risk.
6. **Investment Approach:** Concentrated picks vs. diversified basket/ETF; specific names with rationale and sizing posture.
7. **Key Metrics to Track:** Leading indicators that confirm or invalidate the sector thesis.

---

## Output

Produce a single portable markdown report:

```markdown
# SECTOR — Sector Thesis (DATE)

## Sector Overview
<What the sector is, key sub-segments, TAM, and expected growth rate.>

## Demand Drivers
- **Secular:** <structural multi-year drivers>
- **Cyclical:** <capex/macro/inventory cycles>
- **Durability:** <how resilient demand is across a downturn>

## Supply & Competition
<Value chain, key bottlenecks, moats, and barriers to entry.>

## Comparative Analysis
| Ticker | Price | Mkt Cap | Fwd P/E | Rev Growth | Gross Margin | Op Margin | Role |
|--------|-------|---------|---------|------------|--------------|-----------|------|
| ... | ... | ... | ... | ... | ... | ... | ... |

- **Best value:** <Ticker — cheapest relative to durable growth>
- **Best growth:** <Ticker — fastest grower with reasonable valuation>
- **Best quality:** <Ticker — strongest margins, moat, and balance sheet>
- **Avoid:** <Ticker — overvalued or structurally challenged>

## Sector-Level Risks
- **Regulatory / geopolitical:** <risk>
- **Macro sensitivity:** <risk>
- **Technology disruption:** <risk>
- **Valuation / cycle risk:** <risk>

## Investment Approach
<How to play the sector: specific stock picks with rationale, or ETF vs. concentrated names, and sizing considerations.>

## Key Metrics to Track
- <leading indicator 1>
- <leading indicator 2>
- <leading indicator 3>

> Not financial advice. This is an AI research tool — do your own due diligence.
```
