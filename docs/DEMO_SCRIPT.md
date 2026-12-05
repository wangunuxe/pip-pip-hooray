# Pip Pip Hooray — Demo Script (≤ 3:15) + Judge Q&A

Recorded from **pre-computed tables** (one full agent run already stored in ClickHouse + Langfuse). No live LLM calls during recording.

> Real ClickPy data through 2026-12-03. Numbers still in `[brackets]` come from the real agent run (verdicts + trace URL) and must be filled before recording. Rehearse with a timer: hard stop at 3:15.

## Script (≤ 3:15 — judging slot is 5 min including Q&A)

### 0:00–0:15 — Hook
**Screen:** cchardet, ansicolors, dask-expr charts side by side, all spiking the same week.
**Say:** "Three unrelated packages break out in the same week: ~1.55x lift, ~7 million downloads each. PyPI's `ci` flag says 98.2–99.8% of it is *not* CI. A detector that trusts that flag reports three breakouts. Watch."

### 0:15–1:00 — One click: plan, SQL, forecast
**Action:** click **Generate this week's briefing** ("What should DevRel act on this week?").
**Screen (fast cuts):** orchestrator plan → SQL calling `timestral_forecast(...)` → q10–q90 band with total + non-CI lines.
**Say:** "Mistral Large 4 splits the question across five agents. The data agent measured a `[X%]` drop in total PyPI downloads since late August and switched everything to share-of-PyPI. Forecasts come from Timestral, called straight from ClickHouse SQL: 28-day quantile bands for 2,017 packages."

### 1:00–1:45 — Fleet vs organic (D1)
**Screen:** Streamlit tab "Fleet vs organic": three cards, 6 signals each, plus agent-client-protocol.
**Say:** "Six signals, not one field. All three share one fingerprint: 98.8–99.4% US, 98.1–99.6% pip, 95.7–99.9% one version. Not three breakouts — one machine fleet. Verdict: ignore. agent-client-protocol: 1.71x, 216 countries, the US only 49% — real developers."
**Say (one line):** "The orchestrator doesn't waste effort on the fleet: it skips competitor benchmarking for bots and wide-interval packages."

### 1:45–2:25 — Real breakout → where ClickHouse is behind (D2) → human gate
**Screen:** real-breakout card: band, non-CI line, competitor panel.
**Say:** "`[package]`: above q95 on `[N]` of the last 7 days, normalized. Same window: `[competitor]` excess growth `[+X%]`, clickhouse-connect `[+Y%]`. Hypothesis: developers here pick `[competitor]`. Action: build the integration — pending human approval."
**Action:** click **Approve** → `devrel_actions` row flips `pending → approved`.

### 2:25–2:50 — Langfuse, live
**Screen:** refresh the Langfuse trace of this run.
**Say:** "Every prompt, SQL query, and tool call, with cost — `[$X]` for this run. The `orchestrator.route` span shows the short-circuit: `[N]` LLM calls saved. And the approval I just clicked is already here as scores: `critic_agreement`, `rule_vs_llm_agreement`, `human_gate_compliance`."

### 2:50–3:15 — Proof
**Screen:** backtest table → misses list.
**Say:** "2,017 packages, last 28 days held out: median WAPE 0.073 vs 0.084 seasonal-naive, q10–q90 coverage 81%, q95 exceedance 4.75% against a 5% target. Here's where we were wrong. Today's forecasts are stored — score us next week."
**Close:** "Pip Pip Hooray: who real developers pick, where ClickHouse is behind, what to do this week."

## Judge Q&A

**How is this different from other Track 4 teams?**
Three things: the `ci` field is not trusted (cchardet / ansicolors / dask-expr: three "breakouts" with one machine fingerprint, flagged only 0.2–1.8% CI), we answer "who is ClickHouse losing to" (competitor excess growth), and today's forecasts are stored for you to score.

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
Show the misses table: worst-coverage packages and the reason (release day, holidays, the August drop). Also: our first counter-example idea, cedarpy, turned out to be collapsing (0.11x) on the real data, so we dropped it — we check claims against data. Historical breakouts (uv, polars…) predate the `ci` field, so those backtests use total downloads only.

**Why does the orchestrator skip some packages?**
Machine-fleet and wide-interval packages get no recommendation anyway, so benchmarking them would only burn LLM calls. The skip is logged as an `orchestrator.route` span with `llm_calls_saved`.
