# Pip Pip Hooray — Demo Script (≤ 3:00) + Judge Q&A

Follows the organizers' five beats: **01** question → **02** orchestrator plan and which agent takes each step → **03** the SQL and forecast call → **04** the decision with its range → **05** the Langfuse trace with latency and cost.

Recorded from the final snapshot (run `run-20261205-140640-5ac3`, `PPH_REPLAY=1`). No live LLM calls during recording. All numbers below are from that run.

| Beat | Time | Screen | Say |
|---|---|---|---|
| 01 Cold open | 0:00–0:11 | `video/coldopen/coldopen.mp4` (built by `video/coldopen/build.sh`): AI-generated photoreal stills of our headset meerkat, slow push-in — meerkat developer typing `pip install agent-client-protocol` → meerkat stand-up, whiteboard "What should we act on this week?" → meerkat on sentinel duty in a server aisle | "Every day, developers pick new tools. Every Monday, DevRel asks: what should we act on this week? But millions of those downloads are machines." |
| 01 Question | 0:11–0:20 | Header card (Langfuse `#37bf191a` · Cost $0.041 · Rule↔LLM agree 100% · Human gate 100%), **Weekly briefing** tab → click **Generate this week's briefing**. Pixel meerkat is already patrolling; Langfuse minimap docked bottom-left of the sidebar | "So we ask Pip Pip Hooray." |
| 02 Plan + agents | 0:20–0:45 | Zoom on the **Multi-agent orchestration** strip: `1. Orchestrator → 2. Data Agent → 3. Forecast UDF → 4. Critic (6 signals) → 5. Benchmark → 6. Drafter & Gate`, then replay step 1 (plan) and step 2 (normalization note). Minimap shows the same path as Langfuse spans: plan → data → timestral → non-CI → ci split → critic → route → bench → drafter → final → human | "Mistral Large 4 writes the plan: focus on data, vector and observability packages, require 4+ days above q95, benchmark competitors. Each step goes to an agent. The data agent finds all-PyPI downloads fell 13.8% since late August, so every series is rebased to share of PyPI." |
| 03 SQL + forecast | 0:45–1:15 | Replay step 3 (`INSERT INTO radar.forecasts … SELECT timestral_forecast(series, 28, 'Timestral-209M')`), step 4 (agent-client-protocol q10–q90 band, total + non-CI) | "The numbers come from one SQL statement: ClickHouse pipes each series into Timestral through a UDF and writes 28 days of quantiles for 2,017 packages into a table." |
| 04 Decision with range | 1:15–2:05 | **Fleet vs organic** tab: meerkat walks to cchardet, "sniff… sniff…", shakes, stamps **FLEET → IGNORE** (minimap: critic → route, "LLM call saved"); then agent-client-protocol → hops, **ORGANIC ✓** "Pip pip hooray!" (minimap → bench). **Approval queue**: agent-client-protocol `integration` card stamped **WAITING FOR HUMAN** ("I won't act alone — press Approve or Reject") → click **Approve** → meerkat cheers **APPROVED! HOORAY!**, minimap reaches `human` | "Our critic — the meerkat — checks six signals, not one flag: 99% US, 99% pip, one pinned version — one machine fleet, ignore. agent-client-protocol is real: 216 countries, US 49%. Decision: **build the ClickHouse connector, sized for 2.13M non-CI downloads/day at q90, or 1.45M/day at the median.** Same window, duckdb is +15.6% above forecast, clickhouse-connect +0.3% — a hypothesis, so it waits for a human." |
| 05 Langfuse | 2:05–2:40 | Click **open ↗** on the minimap → [public trace of this run](https://cloud.langfuse.com/project/cmxae4c9f01eead0juafiai6a/traces/37bf191a30418098aefa829e104fc153): header latency + cost → `orchestrator.route` (`llm_calls_saved` = 7) → Scores | "The minimap was this trace. The Langfuse trace for that exact run: 2 minutes 41 seconds, $0.041. Every prompt, SQL query and tool call. The router skipped 7 LLM calls on bots. And the approval I just clicked is already a score." |
| Close | 2:40–3:00 | **Backtest** tab → misses list | "Held-out 28 days: median WAPE 0.073 vs 0.084 seasonal-naive, 81% inside q10–q90. Today's forecasts are stored — score us next week. Pip Pip Hooray." |

## Recording notes

- The meerkat patrols on its own: it inspects one unvisited card at a time (~7 s each), top to bottom. Let it finish a card before scrolling. Clicking anywhere summons it there ("On my way!"); the control bar has **Meerkat patrolling** (pause), **Cheer**, **Alert**. Reload the page before each take so every card is unvisited again.
- Keep the sidebar open so the minimap stays docked bottom-left and doesn't cover data.
- The replay UI shows the plan as JSON without agent names; beat 02 shows agent ownership through the orchestration strip and the minimap.
- The agent-client-protocol card's competitor note says duckdb +38.2% (LLM-computed total growth). The benchmark figure is +15.6% (share-normalized excess growth). Don't zoom on that line; say +15.6%.
- Use only the public trace `37bf191a…`. Older traces are private.
- Don't present acryl-datahub as organic growth: it is a Singapore mirror (101% of its increase from SG).

## Fallback numbers

| Item | Value |
|---|---|
| Run | `run-20261205-140640-5ac3` (mistral-large-4) |
| Latency / cost | 161 s / $0.041 |
| `llm_calls_saved` | 7 |
| `rule_vs_llm_agreement` / `human_gate_compliance` | 1.00 / 1.00 |
| bot_or_ci | cchardet, ansicolors, dask-expr, papermill, swifter, acryl-datahub |
| real_growth | agent-client-protocol, datadog-api-client, onnx-ir |
| agent-client-protocol 28d forecast | non-CI median 1.45M/day (q90 2.13M); total median 1.73M/day (q90 2.58M) |
| All-PyPI drop since late Aug | −13.8% |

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
