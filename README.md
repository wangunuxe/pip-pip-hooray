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
| q95 exceedance | 4.75% (share-normalized); 2.23% (raw totals) | — |

**The `ci` flag is not enough:** cchardet, ansicolors and dask-expr "break out" together (~1.55x, ~7M downloads each in 7 days) with one fingerprint — 98.8–99.4% US, 98.1–99.6% pip, 95.7–99.9% one version — while PyPI's `ci` flag marks only 0.2–1.8% as CI. Our Critic flags them as one machine fleet. Contrast: agent-client-protocol (1.71x, 216 countries, US 49%).

Today's 28-day forecasts are stored in the `forecasts` table with creation time and cutoff, so they can be scored against future data.

## Run the demo from snapshot

1. Install a local ClickHouse server using the [official installation guide](https://clickhouse.com/docs/install) and start its HTTP interface on `localhost:8123` (the default rootless setup uses user `default` with an empty password).
2. Install the Python dependencies with `pip install -r requirements.txt`.
3. Copy `data/pph_snapshot.tar.gz` into this repository and extract it:
   ```bash
   mkdir -p data
   tar -xzf data/pph_snapshot.tar.gz -C data
   ```
4. Load the Parquet data and create the `radar` schema over ClickHouse HTTP:
   ```bash
   python scripts/load_snapshot.py --snapshot data/snapshot
   ```
   Set `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`, `CLICKHOUSE_USER`, and `CLICKHOUSE_PASSWORD` if your server differs from the defaults.
5. Start the UI in replay mode:
   ```bash
   PPH_REPLAY=1 streamlit run app.py
   ```

Replay reads the stored plans, briefings, and Timestral forecast bands from ClickHouse; it does not call an LLM or require the Timestral UDF. The loader recreates the share view from `downloads_daily`.

## Links

- Demo video: `[ ]`
- Langfuse project: https://cloud.langfuse.com/project/cmxae4c9f01eead0juafiai6a — public trace of the demo run: https://cloud.langfuse.com/project/cmxae4c9f01eead0juafiai6a/traces/37bf191a30418098aefa829e104fc153
- PRD: [PRD-pip-pip-hooray.md](PRD-pip-pip-hooray.md)
- Demo script & judge Q&A: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

## Built during the event

Built today (2026-12-05):

- ClickPy ingestion with silent-truncation detection and query splitting; data loaded into our own ClickHouse.
- `timestral_forecast(...)` executable UDF, total and share-normalized forecasts, held-out backtest.
- Critic rules: 6 signals, fleet fingerprint, growth attribution by country.
- Mistral Large 4 orchestrator and sub-agents, conditional short-circuit routing, Langfuse traces and scores.
- Human-gated action queue, competitor benchmark, Streamlit UI with replay mode.
- Roaming pixel-meerkat guide and Langfuse trace minimap.

Pre-existing: public ClickPy data, the Timestral-209M model, the Mistral, ClickHouse and Langfuse SDKs, Streamlit.
