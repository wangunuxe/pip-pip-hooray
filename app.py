"""Pip Pip Hooray UI: compare fleet signals, review action cards, and inspect forecasts."""
import json
import os

import altair as alt
import pandas as pd
import streamlit as st

from radar.db import get_client
from radar.rules import growth_attribution, rule_verdict
from radar.meerkat import meerkat_guide
from radar.theme import apply_theme

st.set_page_config(page_title="Pip Pip Hooray", page_icon="assets/logo.png", layout="wide")
ch = get_client()


def q(sql):
    return ch.query_df(sql)


HEADER_SQL = """
    WITH (SELECT argMax(run_id, started_at) FROM radar.runs WHERE status = 'done' AND trigger = 'manual') AS rid
    SELECT rid AS run_id,
           (SELECT any(langfuse_trace_id) FROM radar.runs WHERE run_id = rid) AS trace_id,
           (SELECT any(cost_usd) FROM radar.runs WHERE run_id = rid) AS cost,
           (SELECT count() FROM radar.critic_verdicts WHERE run_id = rid) AS n_verdicts,
           (SELECT countIf(verdict != 'real_growth') FROM radar.critic_verdicts WHERE run_id = rid) AS skipped,
           (SELECT countIf(verdict = rule_verdict) FROM radar.critic_verdicts WHERE run_id = rid) AS n_agree,
           (SELECT count() FROM radar.devrel_actions WHERE run_id = rid) AS n_actions,
           (SELECT countIf(status = 'pending') FROM radar.devrel_actions WHERE run_id = rid) AS n_pending,
           (SELECT countIf(status IN ('pending', 'approved', 'rejected')) FROM radar.devrel_actions WHERE run_id = rid) AS n_gated
"""
header = q(HEADER_SQL).iloc[0]
trace_url = f"https://cloud.langfuse.com/project/cmxae4c9f01eead0juafiai6a/traces/{header.trace_id}" if header.trace_id else None
gate = f"{header.n_gated / header.n_actions:.0%}" if header.n_actions else "—"
apply_theme(
    "Signal over noise: catch real Python adoption before it peaks, ignore CI fleets, and park every action for a human.",
    {"trace_url": trace_url, "trace_id": header.trace_id or "", "run_id": header.run_id,
     "cost": "—" if pd.isna(header.cost) else f"${float(header.cost):.3f}",
     "agreement": f"{header.n_agree / header.n_verdicts:.0%}" if header.n_verdicts else "—", "gate": gate, "pending": f"{header.n_pending}/{header.n_actions}"},
    ["Mistral Large 4 · plan, route, short-circuit",
     "Share-normalized · CI split · truncation-safe SQL",
     "timestral_forecast() in ClickHouse · q10–q95",
     f"Fleet fingerprint · {header.n_verdicts} verdicts",
     f"T-7d cutoff · skipped for {header.skipped} non-breakouts",
     f"{header.n_actions} cards · sandboxed until approval"])
replay_default = os.getenv("PPH_REPLAY", "1").strip().lower() not in {"0", "false", "no", "off"}
replay_mode = st.sidebar.toggle("Replay latest briefing (no LLM calls)", value=replay_default)
with st.sidebar:
    meerkat_guide(st.toggle("Meerkat guide", value=True))

tab_fleet, tab_brief, tab_queue, tab_backtest, tab_bench, tab_pkg = st.tabs(
    ["Fleet vs organic", "Weekly briefing", "Approval queue", "Backtest", "ClickHouse vs competitors", "Package explorer"])

with tab_fleet:
    fleet_packages = ["cchardet", "ansicolors", "dask-expr", "agent-client-protocol"]
    package_list = ", ".join(f"'{package}'" for package in fleet_packages)
    fleet = q(f"""
        WITH
          (SELECT max(date) FROM radar.downloads_daily) AS as_of,
          (SELECT argMax(run_id, tuple(made_at, run_id)) FROM radar.forecasts WHERE kind = 'detect_share') AS detect_run,
          (SELECT argMax(run_id, tuple(made_at, run_id)) FROM radar.forecasts WHERE kind = 'live_share') AS live_run,
          concentration AS (
            SELECT package,
                   argMaxIf(total, loaded_at, window = 'recent') AS recent_total,
                   argMaxIf(total, loaded_at, window = 'baseline') AS baseline_total,
                   argMaxIf(n_countries, loaded_at, window = 'recent') AS n_countries,
                   argMaxIf(top_country, loaded_at, window = 'recent') AS top_country,
                   argMaxIf(top_country_share, loaded_at, window = 'recent') AS r_top_country_share,
                   argMaxIf(top_country_share, loaded_at, window = 'baseline') AS base_top_country_share,
                   argMaxIf(top_installer, loaded_at, window = 'recent') AS top_installer,
                   argMaxIf(top_installer_share, loaded_at, window = 'recent') AS top_installer_share,
                   argMaxIf(top_version, loaded_at, window = 'recent') AS top_version,
                   argMaxIf(top_version_share, loaded_at, window = 'recent') AS top_version_share
            FROM radar.concentration
            WHERE package IN ({package_list}) AND window IN ('recent', 'baseline')
            GROUP BY package
          ),
          share_detect AS (
            SELECT f.package,
                   countIf(s.share_ppm > f.q95) AS days_above_q95,
                   sum(s.share_ppm) / greatest(sum(f.q50), 1) AS lift
            FROM radar.forecasts AS f
            INNER JOIN radar.downloads_share_daily AS s
              ON s.package = f.package AND s.date = f.target_date
            WHERE f.run_id = detect_run AND f.kind = 'detect_share'
              AND f.package IN ({package_list})
            GROUP BY f.package
          ),
          interval_width AS (
            SELECT package, avg((q90 - q10) / q50) AS interval_width_ratio
            FROM radar.forecasts
            WHERE run_id = live_run AND kind = 'live_share' AND q50 > 0
              AND package IN ({package_list})
            GROUP BY package
          ),
          share_forecast AS (
            SELECT package, avg(q50) AS share_ppm
            FROM radar.forecasts
            WHERE run_id = live_run AND kind = 'live_share' AND package IN ({package_list})
            GROUP BY package
          ),
          universe_7d AS (
            SELECT avg(daily_total) AS avg_universe_daily
            FROM (
                SELECT date, sum(downloads) AS daily_total
                FROM radar.downloads_daily FINAL
                WHERE date > as_of - 7 AND date <= as_of
                GROUP BY date
            )
          ),
          ci AS (
            SELECT package,
                   sumIf(ci_downloads, date > as_of - 7)
                     / greatest(sumIf(ci_downloads + nonci_downloads + unknown_downloads, date > as_of - 7), 1) AS ci_share_7d,
                   (sumIf(nonci_downloads, date > as_of - 7) / 7)
                     / greatest(sumIf(nonci_downloads, date <= as_of - 7) / 28, 1) AS nonci_lift,
                   countIf(date > as_of - 7) > 0 AS ci_split_available
            FROM radar.downloads_ci_daily FINAL
            WHERE package IN ({package_list}) AND date > as_of - 35 AND date <= as_of
            GROUP BY package
          ),
          top_day AS (
            SELECT package, max(downloads) / greatest(sum(downloads), 1) AS top_day_share_7d
            FROM radar.downloads_daily FINAL
            WHERE package IN ({package_list}) AND date > as_of - 7 AND date <= as_of
            GROUP BY package
          )
        SELECT package, share_detect.days_above_q95, share_detect.lift,
               ci.ci_share_7d, ci.nonci_lift, ci.ci_split_available,
               concentration.n_countries, concentration.top_country,
               concentration.r_top_country_share AS top_country_share,
               concentration.recent_total, concentration.baseline_total, concentration.base_top_country_share,
               concentration.top_installer, concentration.top_installer_share,
               concentration.top_version, concentration.top_version_share,
               top_day.top_day_share_7d, interval_width.interval_width_ratio,
               share_forecast.share_ppm / 1000000 * universe_7d.avg_universe_daily AS forecast_downloads_per_day
        FROM (SELECT arrayJoin([{package_list}]) AS package)
        LEFT JOIN share_detect USING (package)
        LEFT JOIN ci USING (package)
        LEFT JOIN concentration USING (package)
        LEFT JOIN top_day USING (package)
        LEFT JOIN interval_width USING (package)
        LEFT JOIN share_forecast USING (package)
        CROSS JOIN universe_7d
        ORDER BY indexOf([{package_list}], package)""")
    if len(fleet):
        cols = st.columns(4)
        for col, row in zip(cols, fleet.itertuples(index=False)):
            evidence = row._asdict()
            evidence["top_country_share_of_increase"], evidence["rest_lift"] = growth_attribution(
                row.recent_total, row.baseline_total,
                row.top_country_share, row.base_top_country_share,
            )
            evidence["ci_split_available"] = bool(evidence["ci_split_available"]) if not pd.isna(evidence["ci_split_available"]) else False
            verdict = rule_verdict(evidence)

            def percentage(value):
                return "—" if value is None or pd.isna(value) else f"{float(value) * 100:.1f}%"

            def text(value):
                return "—" if value is None or pd.isna(value) else str(value)

            badge_kind, badge_text, call_text = {
                "bot_or_ci": ("bot", "CI_OR_BOT · machine fleet",
                              "<b>Ignore.</b> One country, one installer, one version: the increase is a fleet, not developers. Benchmark skipped."),
                "real_growth": ("real", "REAL GROWTH",
                                "<b>Real breakout.</b> Spread across countries and installers. Draft outreach, waits for a human."),
            }.get(verdict, ("warn", "NEEDS_HUMAN",
                            "<b>Unclear.</b> Signals disagree or the interval is too wide. A human decides."))
            lift = "—" if pd.isna(row.lift) else f"{float(row.lift):.2f}×"
            forecast_daily = "—" if pd.isna(row.forecast_downloads_per_day) else f"{float(row.forecast_downloads_per_day):,.0f}"
            countries = "—" if pd.isna(row.n_countries) else str(int(row.n_countries))
            rest_lift = "—" if evidence["rest_lift"] is None else f"{evidence['rest_lift']:.3f}×"
            role = "Organic contrast" if row.package == "agent-client-protocol" else "Fleet fingerprint comparison"
            signals = [
                ("CI share · 7d", percentage(row.ci_share_7d)),
                ("Countries · top country", f"{countries} · {text(row.top_country)} ({percentage(row.top_country_share)})"),
                ("Top installer", f"{text(row.top_installer)} ({percentage(row.top_installer_share)})"),
                ("Top version", f"{text(row.top_version)} ({percentage(row.top_version_share)})"),
                ("Increase from top country · rest-of-world lift",
                 f"{percentage(evidence['top_country_share_of_increase'])} · {rest_lift}"),
                ("Top-day share · 7d", percentage(row.top_day_share_7d)),
            ]
            sig_html = "".join(f"<div><span>{k}</span><b>{v}</b></div>" for k, v in signals)
            with col.container(border=True):
                st.markdown(
                    f'<div class="pph-k"><h3>{row.package}</h3><span class="pph-pill">{role}</span></div>'
                    f'<span class="pph-v {badge_kind}">{badge_text}</span>'
                    f'<div class="pph-big">{lift}</div><div class="pph-small">share lift vs Timestral median (7d)</div>'
                    f'<div class="pph-big" style="font-size:1.15rem">{forecast_daily}<span class="pph-small"> /day forecast</span></div>'
                    f'<div class="pph-small">normalized to all-PyPI baseline</div>'
                    f'<div class="pph-sig">{sig_html}<div><span>Rule verdict</span><b>{verdict}</b></div></div>'
                    f'<div class="pph-call {badge_kind}">{call_text}</div>',
                    unsafe_allow_html=True)
    else:
        st.info("No fleet comparison data is available yet.")

with tab_brief:
    req = st.text_input("Request", "What should DevRel act on this week?")
    if st.button("Generate this week's briefing", type="primary"):
        if replay_mode:
            stored_run = q("""SELECT run_id FROM radar.runs
                              WHERE status = 'done' AND trigger = 'manual'
                              ORDER BY started_at DESC LIMIT 1""")
            if len(stored_run):
                st.session_state["replay_run_id"] = stored_run.iloc[0]["run_id"]
                st.session_state["replay_step"] = 1
                st.rerun()
            else:
                st.warning("No completed manual run is stored yet. Turn replay off to run the agents.")
        else:
            from radar.agents import run
            with st.spinner("Orchestrator → data → Timestral → critic → benchmark → drafter …"):
                res = run(req)
            st.session_state["last"] = res
            st.success(f"Run {res['run_id']} · cost ${res['cost_usd']:.4f}")
            if res.get("trace_url"):
                st.markdown(f"[Open Langfuse trace]({res['trace_url']})")

    replay_run_id = st.session_state.get("replay_run_id") if replay_mode else None
    if replay_run_id:
        stored = q(f"SELECT plan FROM radar.runs WHERE run_id = '{replay_run_id}' LIMIT 1")
        if len(stored):
            plan = json.loads(stored.iloc[0]["plan"])
            step = int(st.session_state.get("replay_step", 1))
            if step >= 1:
                st.subheader("1. Orchestrator plan")
                st.json({key: plan.get(key) for key in (
                    "focus_categories", "min_days_above_q95", "max_candidates",
                    "include_competitor_benchmark", "rationale"
                )})
            if step >= 2:
                st.subheader("2. Data-agent normalization note")
                st.info(plan.get("normalization_note", "No stored normalization note."))
            if step >= 3:
                st.subheader("3. Timestral SQL")
                st.code(plan.get("forecast_sql", "SELECT timestral_forecast(series, 28, 'Timestral-209M')"), language="sql")
            if step >= 4:
                st.subheader("4. Forecast bands")
                candidates = q(f"""SELECT package FROM radar.critic_verdicts
                                   WHERE run_id = '{replay_run_id}' ORDER BY package""")
                if len(candidates):
                    package = st.selectbox(
                        "Candidate",
                        candidates["package"].tolist(),
                        key=f"replay-candidate-{replay_run_id}",
                    )
                    escaped_package = package.replace("'", "''")
                    live_run_id = plan.get("live_run_id", f"live-{replay_run_id}")
                    has_ci = int(ch.command(
                        f"SELECT count() FROM radar.downloads_ci_daily FINAL WHERE package = '{escaped_package}'"
                    )) > 0
                    kinds = ["live_total", "live_nonci"] if has_ci else ["live_total"]
                    forecast_kinds = ", ".join(f"'{kind}'" for kind in kinds)
                    bands = q(f"""SELECT target_date, kind, q10, q50, q90 FROM radar.forecasts
                                  WHERE run_id = '{live_run_id}' AND package = '{escaped_package}'
                                    AND kind IN ({forecast_kinds})
                                  ORDER BY target_date""")
                    if len(bands):
                        area = alt.Chart(bands).mark_area(opacity=0.18).encode(
                            x=alt.X("target_date:T", title="Date"),
                            y=alt.Y("q10:Q", title="Downloads/day"),
                            y2="q90:Q",
                            color=alt.Color("kind:N", title="Forecast"),
                            tooltip=["target_date:T", "kind:N", "q10:Q", "q50:Q", "q90:Q"],
                        )
                        median = alt.Chart(bands).mark_line(strokeWidth=2).encode(
                            x=alt.X("target_date:T", title="Date"),
                            y=alt.Y("q50:Q", title="Downloads/day"),
                            color=alt.Color("kind:N", title="Forecast"),
                            tooltip=["target_date:T", "kind:N", "q50:Q"],
                        )
                        st.altair_chart((area + median).properties(height=320), width="stretch")
                    else:
                        st.info("No forecast bands are stored for this candidate.")
                briefing = q(f"SELECT content FROM radar.briefings WHERE run_id = '{replay_run_id}' LIMIT 1")
                if len(briefing):
                    st.markdown(briefing.iloc[0]["content"])
            if step < 4 and st.button("Reveal next step", key=f"replay-next-{replay_run_id}"):
                st.session_state["replay_step"] = step + 1
                st.rerun()
    runs = q("SELECT run_id, started_at, status, cost_usd, langfuse_trace_id FROM radar.runs ORDER BY started_at DESC LIMIT 10")
    if len(runs):
        run_id = st.selectbox("Run", runs["run_id"])
        b = q(f"SELECT content FROM radar.briefings WHERE run_id = '{run_id}'")
        if len(b):
            st.markdown(b["content"].iloc[0])
        v = q(f"SELECT package, verdict, rule_verdict, confidence, reason, evidence FROM radar.critic_verdicts WHERE run_id = '{run_id}'")
        st.subheader("Critic verdicts (PyPI `ci` flag is not definitive)")
        st.dataframe(v, width="stretch", hide_index=True)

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
                if c2.button("Approve", key=f"a-{r.run_id}-{r.package}"):
                    from radar.agents import decide
                    decide(r.run_id, r.package, "approved"); st.rerun()
                if c2.button("Reject", key=f"r-{r.run_id}-{r.package}"):
                    from radar.agents import decide
                    decide(r.run_id, r.package, "rejected"); st.rerun()

with tab_backtest:
    bt = q("""SELECT run_id, any(model) AS model, any(cutoff_date) AS cutoff, count() AS packages,
                     quantileExact(0.5)(wape) AS median_wape, quantileExact(0.5)(baseline_wape) AS median_naive_wape,
                     avg(wape < baseline_wape) AS beats_naive, avg(coverage_q10_q90) AS coverage_q10_q90
              FROM radar.backtest_results GROUP BY run_id ORDER BY cutoff DESC""")
    st.markdown("Held-out last 28 days. Seasonal-naive = repeat the last observed week. Target q10–q90 coverage: 0.80.")
    st.dataframe(bt, width="stretch", hide_index=True)
    if len(bt):
        rid = st.selectbox("Backtest run", bt["run_id"])
        worst = q(f"""SELECT package, wape, baseline_wape, coverage_q10_q90 FROM radar.backtest_results
                      WHERE run_id = '{rid}' ORDER BY wape DESC LIMIT 15""")
        st.markdown("**Where Timestral missed most** (honest misses)")
        st.dataframe(worst, width="stretch", hide_index=True)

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
