# Earnings Review — Post-Earnings Analysis

Post-earnings breakdown of a company's latest quarterly report: reported numbers vs. estimates, guidance, call takeaways, market reaction, and whether the long-term thesis got stronger or weaker.

---

## Gotchas

- **Verify earnings actually dropped.** If the latest reported quarter in `stock-data.py earnings` is >3 months old and web search shows no fresh release, tell the user the report has not been released yet (and note the upcoming earnings date).
- **Pre-market / after-hours caveat.** If the company just reported outside regular market hours and the stock has not traded a full session yet, note that the market reaction is preliminary/extended-hours.
- **Verify the quarter and year.** Web search can surface analyst commentary from an earlier quarter. Confirm the exact fiscal quarter and year before citing revenue, EPS, or guidance numbers.

---

## Step 1 — Data Collection

Run these in parallel:

```bash
python3 scripts/stock-data.py earnings     TICKER
python3 scripts/stock-data.py fundamentals TICKER
python3 scripts/stock-data.py quote        TICKER
```

Gather recent earnings details with your agent's web search (or optional `scripts/perplexity.sh search --recent=week ...`):
- Reported revenue, EPS, segment breakdown, and management guidance (next quarter + full year)
- Earnings call highlights and analyst Q&A pushback
- Post-earnings stock reaction and Wall Street revisions

If prior research notes exist in the current workspace or conversation, read them so you can explicitly assess how this quarter changes the existing thesis.

---

## Step 2 — Analyze the Quarter

1. **The Numbers:** Compare reported EPS and revenue against consensus estimates (beat/miss % and YoY growth). Include key segment/KPI breakdowns (e.g., cloud growth, ARR, margins, FCF, unit volumes).
2. **Guidance:** Next-quarter and full-year guidance vs. consensus. Raised, maintained, or lowered? Any conservative sandbagging vs. genuine deceleration?
3. **Key Takeaways from the Call:** 3–5 concrete points management emphasized and the toughest questions analysts pushed on.
4. **Market Reaction:** How the stock moved, whether the move looks justified or an overreaction, and what the market is pricing in now.
5. **Thesis Impact:** Did the 3–5 year bull case get stronger, unchanged, or weaker? Any new catalysts or thesis-breaking risks? Updated valuation/entry view if warranted.
6. **What to Watch:** Specific metrics or milestones to track before next quarter.

---

## Output

Produce a single portable markdown report:

```markdown
# TICKER — Earnings Review (Q# FY#### | DATE)

## The Numbers
| Metric | Estimate | Actual | Beat / Miss | YoY |
|--------|----------|--------|-------------|-----|
| EPS | $X.XX | $X.XX | +/-X.X% | +/-X% |
| Revenue | $X.XXB | $X.XXB | +/-X.X% | +/-X% |

**Segment / KPI highlights:**
- <key segment or operational metric>
- <margins / FCF / NRR / customer growth>

## Guidance
<Next-quarter and full-year guidance vs. consensus — raised, inline, or lowered, and why.>

## Key Takeaways from the Call
- <takeaway 1>
- <takeaway 2>
- <takeaway 3>

## Market Reaction
<How the stock traded post-release (note if extended-hours), whether the reaction looks justified, and what is priced in now.>

## Thesis Impact
- **Direction:** Bull case stronger / Unchanged / Weaker
- **What changed:** <2–3 sentences tying this quarter to the 3–5 year thesis>
- **New catalysts / risks:** <concrete additions>
- **Valuation / entry note:** <updated take if warranted>

## What to Watch Before Next Quarter
- <specific metric or event 1>
- <specific metric or event 2>

> Not financial advice. This is an AI research tool — do your own due diligence.
```
