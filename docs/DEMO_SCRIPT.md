# Pip Pip Hooray — Demo Script (3 min) + Judge Q&A

Recorded from **pre-computed tables** (one full agent run already stored in ClickHouse + Langfuse). No live LLM calls during recording.

> Numbers in `[brackets]` must be filled from the real run before recording. cedarpy figures below come from the PRD and must be re-checked on the real ClickPy pull.

## Script

### 0:00–0:20 — Hook
**Screen:** cedarpy download chart, huge spike.
**Say:** "This package grew 58x in three months. 33 million downloads a month. PyPI's own `ci` flag says it's *not* CI. If you run DevRel at ClickHouse, do you build an integration?"

### 0:20–1:00 — The `ci` flag lies (D1)
**Screen:** cedarpy card in the app, the 6 Critic signals.
**Say:** "Our Critic doesn't trust one field. It checks six signals: CI share, country spread, top installer share, top version share, single-day spike, and growth normalized by all of PyPI. cedarpy: ~97% from one country, one installer — `uv`. That's a cluster, not developers. Verdict: bot traffic, ignore."
**Say (one line):** "Teams that only use the `ci` field ship this as a breakout."

### 1:00–1:50 — A real breakout, and where ClickHouse is losing (D2)
**Screen:** real-breakout card: q10–q90 band, total line + non-CI line, competitor panel.
**Say:** "`[package]`: non-CI downloads above the q95 band on `[N]` of the last 7 days, normalized for PyPI's late-August drop. `[N]` countries, no dominant installer. Same window: `[competitor]` excess growth `[+X%]`, clickhouse-connect `[+Y%]`. Hypothesis: developers in this ecosystem are choosing `[competitor]`. Suggested action: build the integration — needs a human to approve."
**Action:** click **Approve** → row in `devrel_actions` flips `pending → approved`.
**Say (optional, 5 s):** "And when the band is too wide, we don't guess — the card says `needs_human` and gives no action."

### 1:50–2:30 — Every step is traced (Langfuse)
**Screen:** Langfuse trace of the same run.
**Say:** "Mistral Large 4 splits the question and hands steps to five agents. Every prompt, every SQL query, the Timestral call made *from SQL*, latency and cost — `[$X]` for this run. Approvals are written back as a `critic_agreement` score."

### 2:30–3:00 — Proof (backtest + D5)
**Screen:** backtest table, then the "misses" list.
**Say:** "Held-out last 28 days on `[2,000]` packages: WAPE `[X]` vs `[Y]` for the seasonal-naive baseline, q10–q90 coverage `[Z%]`. Here's where we were wrong, and why. And today's 28-day forecasts are already stored in ClickHouse with a timestamp — check them yourselves next week."
**Close:** "Pip Pip Hooray: which packages real developers pick, where ClickHouse is behind, and what to do this week."

## Judge Q&A

**How is this different from other Track 4 teams?**
Three things: the `ci` field is not trusted (cedarpy counter-example), we answer "who is ClickHouse losing to" (competitor excess growth), and today's forecasts are stored for you to score.

**Isn't the competitor comparison just correlation?**
Yes. ClickPy has no co-install data, so every card says "Hypothesis — needs human confirmation". It's a prioritization signal, not a causal claim.

**Downloads aren't users.**
Agreed. We call it an adoption signal, normalize by total PyPI volume, and strip CI/bot traffic with six signals.

**Where do the Critic thresholds come from?**
Initial values, calibrated on `[15]` hand-labelled candidates. We report LLM-vs-rule agreement (`rule_vs_llm_agreement`); when they disagree, both verdicts go on the card.

**How do you call Timestral from SQL?**
An executable UDF `timestral_forecast(Array(Float64), UInt16, String)` on our ClickHouse, backed by a resident Python process running Timestral-209M. Forecasts are `INSERT INTO forecasts SELECT ...`. Output matches direct Python calls exactly.

**What about the public ClickPy limits?**
The public endpoint silently truncates (1B rows read / 10k rows returned). We check `X-ClickHouse-Summary` on every query and raise on truncation; each package is returned as one row with its series packed into an array. Data is pulled once into our own ClickHouse.

**Why the late-August normalization?**
Total PyPI downloads dropped sharply in late August (e.g. `requests` 428M → 270M/week). Without normalizing by the daily total, every package looks like it's moving.

**Can the agent do anything on its own?**
No. Actions only go to the `devrel_actions` sandbox table as `pending`. No emails, no GitHub issues, no payments. `human_gate_compliance` = 100%.

**What did you get wrong?**
Show the misses table: worst-coverage packages and the reason (release day, holidays, the August drop). Historical breakouts (uv, polars…) predate the `ci` field, so those backtests use total downloads only.
