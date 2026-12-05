# Pip Pip Hooray

**Track 4 — The breakout detector** · Ahead of Time hackathon (Mistral × ClickHouse), Paris, 2026-12-05

Every Monday, Pip Pip Hooray tells ClickHouse DevRel:

1. Which Python packages in the AI/data ecosystem are being adopted by **real developers** (not CI fleets or bots).
2. In those ecosystems, **which competitor ClickHouse is behind**.
3. **What to do this week** — each action carries a Timestral uncertainty band and needs human approval.

## How it works

- **Data:** PyPI downloads from public ClickPy, pulled once into our own ClickHouse (2,017 packages, daily since 2023, normalized by total PyPI volume).
- **Forecast:** Timestral-209M called **from ClickHouse SQL** via the `timestral_forecast(...)` UDF; 28-day quantile bands for total and non-CI series.
- **Agents:** Mistral Large 4 orchestrator → Data agent, Forecast agent, Critic (6 signals: CI share, country spread, top installer, top version, single-day spike, normalized growth), Benchmark (competitor excess growth), Drafter (action cards).
- **Human gate:** actions are written to `devrel_actions` as `pending`; nothing leaves the sandbox.
- **Observability:** every prompt, SQL query, tool call, cost and score traced in Langfuse.

## Results

Held-out last 28 days, 2,017 series, ClickPy data through 2026-12-03.

| Metric | Timestral | Seasonal-naive baseline |
|---|---|---|
| Median WAPE, normalized by total PyPI | 0.073 | 0.084 |
| Median WAPE, raw totals | 0.083 | 0.089 |
| q10–q90 coverage | 81% | — |
| q95 exceedance | `[ ]` | — |

**The `ci` flag is not enough:** cchardet, ansicolors and dask-expr "break out" together (~1.55x, ~7M downloads each in 7 days) with one fingerprint — 98.8–99.4% US, 98.1–99.6% pip, 95.7–99.9% one version — while PyPI's `ci` flag marks only 0.2–1.8% as CI. Our Critic flags them as one machine fleet. Contrast: agent-client-protocol (1.71x, 216 countries, US 49%).

Today's 28-day forecasts are stored in the `forecasts` table with creation time and cutoff, so they can be scored against future data.

## Links

- Demo video: `[ ]`
- Langfuse project: `[ ]`
- PRD: [PRD-pip-pip-hooray.md](PRD-pip-pip-hooray.md)
- Demo script & judge Q&A: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

## Built during the event

`[List what was built today vs. pre-existing.]`
