"""Organic Radar — plain UI for the demo: run the agents, review action cards, approve/reject, inspect backtests."""
import json

import pandas as pd
import streamlit as st

from radar.db import get_client

st.set_page_config(page_title="Organic Radar", layout="wide")
ch = get_client()


def q(sql):
    return ch.query_df(sql)


st.title("Organic Radar")
st.caption("Signal over Noise · Timestral forecasts in ClickHouse · Mistral agents · every action waits for a human")

tab_brief, tab_queue, tab_backtest, tab_bench, tab_pkg = st.tabs(
    ["Weekly briefing", "Approval queue", "Backtest", "ClickHouse vs competitors", "Package explorer"])

with tab_brief:
    req = st.text_input("Request", "What should DevRel act on this week?")
    if st.button("Run agents", type="primary"):
        from radar.agents import run
        with st.spinner("Orchestrator → data → Timestral → critic → benchmark → drafter …"):
            res = run(req)
        st.session_state["last"] = res
        st.success(f"Run {res['run_id']} · cost ${res['cost_usd']:.4f}")
        if res.get("trace_url"):
            st.markdown(f"[Open Langfuse trace]({res['trace_url']})")
    runs = q("SELECT run_id, started_at, status, cost_usd, langfuse_trace_id FROM radar.runs ORDER BY started_at DESC LIMIT 10")
    if len(runs):
        run_id = st.selectbox("Run", runs["run_id"])
        b = q(f"SELECT content FROM radar.briefings WHERE run_id = '{run_id}'")
        if len(b):
            st.markdown(b["content"].iloc[0])
        v = q(f"SELECT package, verdict, rule_verdict, confidence, reason, evidence FROM radar.critic_verdicts WHERE run_id = '{run_id}'")
        st.subheader("Critic verdicts (evidence from SQL, native PyPI `ci` field)")
        st.dataframe(v, use_container_width=True, hide_index=True)

with tab_queue:
    acts = q("""SELECT run_id, package, action, priority, status, critic_verdict, card, created_at
                FROM radar.devrel_actions ORDER BY created_at DESC, priority LIMIT 50""")
    st.metric("Pending actions", int((acts["status"] == "pending").sum()) if len(acts) else 0)
    for r in acts.itertuples():
        card = json.loads(r.card) if r.card else {}
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{r.package}** · `{r.action}` · priority **{r.priority}** · critic: `{r.critic_verdict}` · status: **{r.status}**")
            c1.markdown(card.get("headline", ""))
            c1.markdown(f"{card.get('reasoning', '')}  \n*Trade-off:* {card.get('tradeoff', '')}  \n"
                        f"*Forecast:* {card.get('forecast_summary', '')}  \n*Competitors (hypothesis):* {card.get('competitor_note', '')}")
            if r.status == "pending":
                from radar.agents import decide
                if c2.button("Approve", key=f"a-{r.run_id}-{r.package}"):
                    decide(r.run_id, r.package, "approved"); st.rerun()
                if c2.button("Reject", key=f"r-{r.run_id}-{r.package}"):
                    decide(r.run_id, r.package, "rejected"); st.rerun()

with tab_backtest:
    bt = q("""SELECT run_id, any(model) AS model, any(cutoff_date) AS cutoff, count() AS packages,
                     quantileExact(0.5)(wape) AS median_wape, quantileExact(0.5)(baseline_wape) AS median_naive_wape,
                     avg(wape < baseline_wape) AS beats_naive, avg(coverage_q10_q90) AS coverage_q10_q90
              FROM radar.backtest_results GROUP BY run_id ORDER BY cutoff DESC""")
    st.markdown("Held-out last 28 days. Seasonal-naive = repeat the last observed week. Target q10–q90 coverage: 0.80.")
    st.dataframe(bt, use_container_width=True, hide_index=True)
    if len(bt):
        rid = st.selectbox("Backtest run", bt["run_id"])
        worst = q(f"""SELECT package, wape, baseline_wape, coverage_q10_q90 FROM radar.backtest_results
                      WHERE run_id = '{rid}' ORDER BY wape DESC LIMIT 15""")
        st.markdown("**Where Timestral missed most** (honest misses)")
        st.dataframe(worst, use_container_width=True, hide_index=True)

with tab_bench:
    from radar.watchlist import CLICKHOUSE_PACKAGES, COMPETITOR_PACKAGES
    pk = CLICKHOUSE_PACKAGES + COMPETITOR_PACKAGES
    inl = ", ".join(f"'{p}'" for p in pk)
    w = q(f"""SELECT package, toMonday(date) AS week, sum(nonci_downloads) AS nonci, sum(ci_downloads) AS ci
              FROM radar.downloads_ci_daily FINAL WHERE package IN ({inl}) GROUP BY package, week ORDER BY week""")
    if len(w):
        base = w.sort_values("week").groupby("package")["nonci"].transform("first").clip(lower=1)
        w["nonci_index"] = w["nonci"] / base * 100
        st.markdown("Weekly **non-CI** downloads, indexed to 100 at the first week. Same-period growth only — not evidence of user switching.")
        st.line_chart(w.pivot(index="week", columns="package", values="nonci_index"))
        w["ci_share"] = w["ci"] / (w["ci"] + w["nonci"]).clip(lower=1)
        st.markdown("CI share of downloads (native PyPI `ci` field)")
        st.line_chart(w.pivot(index="week", columns="package", values="ci_share"))

with tab_pkg:
    pkg = st.text_input("Package", "duckdb")
    hist = q(f"""SELECT date, downloads FROM radar.downloads_daily FINAL WHERE package = '{pkg}'
                 AND date > (SELECT max(date) FROM radar.downloads_daily) - 120 ORDER BY date""")
    fc = q(f"""SELECT target_date AS date, q10, q50, q90, q95, kind FROM radar.forecasts
               WHERE package = '{pkg}' AND kind IN ('live_total', 'backtest_total')
               AND run_id = (SELECT argMax(run_id, made_at) FROM radar.forecasts WHERE package = '{pkg}' AND kind = 'live_total')
               ORDER BY date""")
    if len(hist):
        df = hist.set_index("date")[["downloads"]]
        if len(fc):
            df = df.join(fc.set_index("date")[["q10", "q50", "q90"]], how="outer")
        st.line_chart(df)
    ci = q(f"""SELECT date, ci_downloads, nonci_downloads FROM radar.downloads_ci_daily FINAL WHERE package = '{pkg}' ORDER BY date""")
    if len(ci):
        st.area_chart(ci.set_index("date"))
