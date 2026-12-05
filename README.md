# Pip Pip Hooray

**Track 4 — The breakout detector** · Ahead of Time hackathon (Mistral × ClickHouse), Paris, 2026-12-05

Every Monday, Pip Pip Hooray tells ClickHouse DevRel:

1. Which Python packages in the AI/data ecosystem are being adopted by **real developers** (not CI fleets or bots).
2. In those ecosystems, **which competitor ClickHouse is behind**.
3. **What to do this week** — each action carries a Timestral uncertainty band and needs human approval.

## How it works

- **Data:** PyPI downloads from public ClickPy, pulled once into our own ClickHouse (`[~2,000]` packages, daily since 2023, normalized by total PyPI volume).
- **Forecast:** Timestral-209M called **from ClickHouse SQL** via the `timestral_forecast(...)` UDF; 28-day quantile bands for total and non-CI series.
- **Agents:** Mistral Large 4 orchestrator → Data agent, Forecast agent, Critic (6 signals: CI share, country spread, top installer, top version, single-day spike, normalized growth), Benchmark (competitor excess growth), Drafter (action cards).
- **Human gate:** actions are written to `devrel_actions` as `pending`; nothing leaves the sandbox.
- **Observability:** every prompt, SQL query, tool call, cost and score traced in Langfuse.

## Results

| Metric | Timestral | Seasonal-naive baseline |
|---|---|---|
| WAPE (held-out 28 days) | `[ ]` | `[ ]` |
| q10–q90 coverage | `[ ]` | — |
| q95 exceedance | `[ ]` | — |

Today's 28-day forecasts are stored in the `forecasts` table with creation time and cutoff, so they can be scored against future data.

## Links

- Demo video: `[ ]`
- Langfuse project: `[ ]`
- PRD: [PRD-pip-pip-hooray.md](PRD-pip-pip-hooray.md)
- Demo script & judge Q&A: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

## Built during the event

`[List what was built today vs. pre-existing.]`
