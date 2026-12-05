"""Pip Pip Hooray multi-agent run: orchestrator -> data -> forecast -> critic -> benchmark -> drafter -> approval queue.

Every LLM call, SQL query and Timestral run is a Langfuse observation inside one trace per run.
Nothing leaves the sandbox: actions are written to radar.devrel_actions with status='pending'.
"""
import datetime as dt
import json
import uuid

from radar import forecast, llm
from radar.db import get_client
from radar.rules import growth_attribution, rule_verdict
from radar.watchlist import CLICKHOUSE_PACKAGES, COMPETITOR_PACKAGES

VERDICTS = ["real_growth", "bot_or_ci", "one_off_spike", "unclear"]
ACTIONS = ["integration", "docs_tutorial", "watch", "ignore"]

ORCH_PLAN = """You are the orchestrator of Pip Pip Hooray, a weekly ecosystem briefing for the ClickHouse DevRel team.
The team has limited people and budget; their worst failures are noticing a rising Python package too late,
or spending effort on fake growth (CI pipelines re-downloading a package, one-day spikes).
Your tools (run by other agents): SQL over PyPI daily downloads for ~2,000 top packages plus a split of
downloads into CI / non-CI (human) for a watchlist; Timestral quantile forecasts run inside ClickHouse;
a critic that classifies normalized-share candidates from evidence; a competitor benchmark; a drafter that writes action cards.
Given the request and data status, return JSON:
{"focus_categories": [subset of the provided categories, or all],
 "min_days_above_q95": integer 3-5 (days out of the last 7 where actual > Timestral q95),
 "max_candidates": integer 5-15,
 "include_competitor_benchmark": true|false,
 "rationale": "one or two sentences"}"""

CRITIC = """You are the critic for Pip Pip Hooray. For each normalized-share breakout candidate you get numeric evidence computed in SQL.
Classify each as exactly one of: real_growth, bot_or_ci, one_off_spike, unclear.
Evidence fields:
- days_above_q95 / days_above_q99: of the last 7 days, how many had share-normalized downloads above Timestral's q95 / q99.
- lift: last-7-day share-normalized downloads / Timestral median expectation; days_above_q95_total and lift_total are the raw-total counterparts.
- top_day_share_7d: largest single day / last-7-day total (1/7 = 0.14 is flat; > 0.4 means one day dominates).
- ci_share_7d, ci_share_prev28d: share of downloads flagged ci=true by PyPI (native field) now vs before.
- nonci_lift: last-7-day non-CI daily average / previous-28-day non-CI daily average.
- nonci_days_above_q95: days in the last 7 where non-CI downloads exceeded Timestral q95 of the non-CI series.
- n_countries, top_country, top_country_share, top_installer, top_installer_share, top_version, top_version_share: latest-loaded recent-window concentration signals; base_* fields are their baseline-window counterparts.
- top_country_share_of_increase: fraction of recent-vs-baseline growth attributable to the recent top country; rest_lift: recent daily downloads outside that country divided by its baseline daily average.
- interval_width_ratio: average over the live share forecast horizon of (q90 - q10) / q50; values > 1.5 mean the forecast is wide.
- fleet_siblings: other candidates with a matching top country and installer, both with concentrated country/installer signals and similar share lift.
- ci_split_available: whether a recent CI split is available.
Guidance:
- PyPI's `ci` flag is unreliable. A shared single-country + single-installer (+ possibly single-version) fingerprint across unrelated packages rising together is a machine fleet even when ci=false; fleet_siblings is evidence of this.
- Growth concentrated in one country while the rest of the world is flat (top_country_share_of_increase >= 0.9 and rest_lift < 1.2) indicates a mirror or machine source, even when ci=false.
- uv dominance alone is normal for modern projects and is not a bot signal.
- bot_or_ci: the fingerprint is fleet-like, or CI is at least half of recent downloads while non-CI lift is below 1.3.
- real_growth: broad country coverage and rising non-CI activity support organic adoption.
- one_off_spike: top_day_share_7d > 0.4.
- unclear: evidence is incomplete or conflicting; interval_width_ratio > 1.5 is unclear.
Do not invent numbers. Return JSON:
{"verdicts": [{"package": str, "verdict": one of the four, "confidence": 0-1,
               "evidence": ["field=value and why it matters", ...], "reason": "one sentence"}]}"""

DRAFTER = """You are the drafter for Pip Pip Hooray, writing action cards for the ClickHouse DevRel team.
Actions: integration (build/ship a ClickHouse connector or integration), docs_tutorial (write a guide/example
using the package with ClickHouse), watch (re-check next week), ignore (noise, no effort).
For each candidate you get the critic verdict, Timestral forecasts for the next 28 days (median and q90 of daily
downloads, total and non-CI if available), its category, and a benchmark of ClickHouse packages vs competitors
(28-day growth and share-normalized excess growth, lift - 1, when detected). Rules:
- bot_or_ci / one_off_spike -> ignore unless there is a strong reason.
- unclear -> watch.
- real_growth -> integration or docs_tutorial; prefer integration for data/DB/dataframe/LLM-framework packages,
  docs_tutorial when an integration path already exists; priority by non-CI lift and forecast size.
- Always state the trade-off (effort vs expected reach, e.g. planning on q50 vs q90).
- Competitor note: compare same-period growth of the candidate, competitors (duckdb, polars, ...) and ClickHouse
  packages. Download data cannot show that users switched or chose a competitor; phrase it as a hypothesis
  ("same-period growth suggests ..., needs confirmation").
Return JSON: {"cards": [{"package": str, "action": one of the four, "priority": "high"|"medium"|"low",
  "headline": "<= 15 words", "reasoning": "2-3 sentences citing numbers", "tradeoff": "1 sentence",
  "competitor_note": "1 sentence or empty", "forecast_summary": "e.g. next 28d median 1.2M/day (q90 1.5M)"}]}"""

ORCH_FINAL = """You are the orchestrator of Pip Pip Hooray. Write the weekly briefing for the ClickHouse DevRel lead from
the critic verdicts and action cards. Markdown, <= 220 words: a 2-sentence summary, then the action cards ordered by
priority (one line each), then one line on what was ignored as noise and why. Every action still needs human
approval; say so. Return JSON: {"briefing_markdown": str}"""


def _q(items):
    return ", ".join("'" + p.replace("'", "\\'") + "'" for p in items)


def data_status():
    return llm.sql("data_status", """
        SELECT (SELECT uniqExact(package) FROM radar.downloads_daily) AS packages_total,
               (SELECT max(date) FROM radar.downloads_daily) AS last_date,
               (SELECT uniqExact(package) FROM radar.downloads_ci_daily) AS packages_ci_split,
        (SELECT max(date) FROM radar.downloads_ci_daily) AS last_ci_date""").iloc[0].to_dict()


def latest_detection(source: str, cutoff: dt.date):
    source_table = "radar.downloads_ci_daily" if source == "nonci" else "radar.downloads_daily"
    ready = llm.sql("reusable_detect_run", f"""
        SELECT run_id FROM radar.forecasts
        WHERE kind = 'detect_{source}' AND cutoff_date = '{cutoff}'
          AND made_at >= (SELECT max(loaded_at) FROM {source_table} FINAL)
        ORDER BY made_at DESC LIMIT 1""")
    if len(ready):
        run_id = ready.iloc[0]["run_id"]
        return run_id, forecast.detection_results(run_id, source=source, min_days=0)
    return forecast.detect(source=source, min_days=0)


def latest_live_run(as_of: dt.date):
    ready = llm.sql("reusable_live_run", f"""
        SELECT run_id FROM radar.forecasts
        WHERE kind IN ('live_total', 'live_nonci', 'live_share') AND cutoff_date = '{as_of}'
          AND made_at >= greatest(
              (SELECT max(loaded_at) FROM radar.downloads_daily FINAL),
              (SELECT max(loaded_at) FROM radar.downloads_ci_daily FINAL))
        GROUP BY run_id
        HAVING uniqExact(kind) = 3
        ORDER BY max(made_at) DESC LIMIT 1""")
    return ready.iloc[0]["run_id"] if len(ready) else None


def ecosystem_shift(packages_total: int) -> dict:
    row = llm.sql("ecosystem_28d_shift", """
        WITH max_date AS (SELECT max(date) AS d FROM radar.downloads_daily FINAL),
        daily AS (
            SELECT date, sum(downloads) AS daily_downloads
            FROM radar.downloads_daily FINAL
            WHERE date >= (SELECT d - 207 FROM max_date)
            GROUP BY date
        ),
        rolling AS (
            SELECT date,
                   avg(daily_downloads) OVER (ORDER BY date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW) AS avg_28d
            FROM daily
        )
        SELECT argMaxIf(date, avg_28d, date >= (SELECT d - 180 FROM max_date)) AS peak_end_date,
               maxIf(avg_28d, date >= (SELECT d - 180 FROM max_date)) AS peak_avg_28d,
               argMax(avg_28d, date) AS latest_avg_28d,
               max(date) AS latest_end_date
        FROM rolling""").iloc[0].to_dict()
    peak = float(row["peak_avg_28d"])
    latest = float(row["latest_avg_28d"])
    change_pct = (latest / peak - 1) * 100 if peak else 0.0
    peak_end_date = str(row["peak_end_date"])
    latest_end_date = str(row["latest_end_date"])
    note = (
        f"all-PyPI (top-{packages_total}) daily downloads changed {change_pct:+.1f}% "
        f"between the 28-day peak ending {peak_end_date} ({peak:,.0f}/day) "
        f"and latest ending {latest_end_date} ({latest:,.0f}/day) → using share-normalized view."
    )
    return {"peak_end_date": peak_end_date, "peak_avg_28d": peak, "latest_avg_28d": latest,
            "latest_end_date": latest_end_date, "change_pct": change_pct, "note": note}


def ensure_ci_split(packages, as_of: dt.date):
    """Data agent recovery step: fetch CI split from ClickPy for candidates that lack it (budgeted, quota-aware)."""
    have = set(llm.sql("ci_coverage", f"""
        SELECT DISTINCT package FROM radar.downloads_ci_daily
        WHERE package IN ({_q(packages)}) AND date >= '{as_of - dt.timedelta(days=7)}'""")["package"])
    missing = [p for p in packages if p not in have]
    if not missing:
        return []
    from radar import pull
    from radar.clickpy import QuotaExceeded
    with llm.lf().start_as_current_observation(name="clickpy:ci_split", as_type="tool",
                                               input={"packages": missing}) as span:
        daily = llm.sql("daily_for_budget", f"""
            SELECT package, date, downloads FROM radar.downloads_daily FINAL
            WHERE package IN ({_q(missing)}) AND date >= '{as_of - dt.timedelta(days=60)}'""")
        daily["date"] = daily["date"].dt.date if hasattr(daily["date"], "dt") else daily["date"]
        try:
            ci, skipped = pull.pull_ci_split(missing, as_of - dt.timedelta(days=60), as_of, daily, total=3e9)
            pull.load("downloads_ci_daily", ci)
            span.update(output={"fetched": sorted(set(ci["package"])), "skipped_over_budget": skipped})
            return sorted(set(ci["package"]))
        except (QuotaExceeded, ValueError) as e:
            span.update(output={"error": str(e)[:300]}, level="WARNING")
            return []


def _fleet_siblings(evidence_by_package, candidates):
    def fingerprint(e):
        country_share = e.get("top_country_share")
        installer_share = e.get("top_installer_share")
        lift = e.get("lift")
        if country_share is None or installer_share is None or lift is None:
            return None
        if country_share < 0.9 or installer_share < 0.95:
            return None
        return e.get("top_country"), e.get("top_installer"), lift

    for package in candidates:
        current = evidence_by_package[package]
        signature = fingerprint(current)
        siblings = []
        if signature is not None and signature[0] and signature[1]:
            country, installer, lift = signature
            for other in candidates:
                if other == package:
                    continue
                other_signature = fingerprint(evidence_by_package[other])
                if (
                    other_signature is not None
                    and other_signature[0] == country
                    and other_signature[1] == installer
                    and abs(other_signature[2] - lift) <= 0.15
                ):
                    siblings.append(other)
        current["fleet_siblings"] = siblings


def evidence(cands, det_share, det_total, det_nonci, as_of: dt.date, live_run: str):
    d = as_of
    ci = llm.sql("critic_ci_evidence", f"""
        SELECT package,
          countIf(date > toDate('{d}') - 7) AS ci_days_7d,
          sumIf(ci_downloads, date > toDate('{d}') - 7)
            / greatest(sumIf(ci_downloads + nonci_downloads + unknown_downloads, date > toDate('{d}') - 7), 1) AS ci_share_7d,
          sumIf(ci_downloads, date <= toDate('{d}') - 7)
            / greatest(sumIf(ci_downloads + nonci_downloads + unknown_downloads, date <= toDate('{d}') - 7), 1) AS ci_share_prev28d,
          (sumIf(nonci_downloads, date > toDate('{d}') - 7) / 7)
            / greatest(sumIf(nonci_downloads, date <= toDate('{d}') - 7) / 28, 1) AS nonci_lift
        FROM radar.downloads_ci_daily FINAL
        WHERE package IN ({_q(cands)}) AND date > toDate('{d}') - 35 AND date <= '{d}'
        GROUP BY package""").set_index("package")
    shape = llm.sql("critic_shape_evidence", f"""
        SELECT package, max(downloads) / greatest(sum(downloads), 1) AS top_day_share_7d
        FROM radar.downloads_daily FINAL
        WHERE package IN ({_q(cands)}) AND date > toDate('{d}') - 7 AND date <= '{d}'
        GROUP BY package""").set_index("package")
    concentration = llm.sql("critic_concentration_evidence", f"""
        SELECT package, window,
               argMax(total, loaded_at) AS total,
               argMax(n_countries, loaded_at) AS n_countries,
               argMax(top_country, loaded_at) AS top_country,
               argMax(top_country_share, loaded_at) AS top_country_share,
               argMax(top_installer, loaded_at) AS top_installer,
               argMax(top_installer_share, loaded_at) AS top_installer_share,
               argMax(top_version, loaded_at) AS top_version,
               argMax(top_version_share, loaded_at) AS top_version_share
        FROM radar.concentration
        WHERE package IN ({_q(cands)}) AND window IN ('recent', 'baseline')
        GROUP BY package, window""")
    intervals = llm.sql("critic_share_interval_evidence", f"""
        SELECT package, avg((q90 - q10) / q50) AS interval_width_ratio
        FROM radar.forecasts
        WHERE run_id = '{live_run}' AND kind = 'live_share' AND package IN ({_q(cands)}) AND q50 > 0
        GROUP BY package""").set_index("package")
    share = det_share.set_index("package")
    tot = det_total.set_index("package")
    non = det_nonci.set_index("package") if len(det_nonci) else None
    out = {}
    for p in cands:
        e = {"package": p}
        if p in share.index:
            r = share.loc[p]
            e.update(days_above_q95=int(r.days_above_q95), days_above_q99=int(r.days_above_q99),
                     lift=float(r.lift))
        if p in tot.index:
            r = tot.loc[p]
            e.update(days_above_q95_total=int(r.days_above_q95), lift_total=round(float(r.lift), 2))
        if p in shape.index:
            e["top_day_share_7d"] = float(shape.loc[p, "top_day_share_7d"])
        e["ci_split_available"] = p in ci.index and int(ci.loc[p, "ci_days_7d"]) > 0
        if p in ci.index:
            r = ci.loc[p]
            e.update(ci_share_7d=float(r.ci_share_7d), ci_share_prev28d=float(r.ci_share_prev28d),
                     nonci_lift=float(r.nonci_lift))
            if non is not None and p in non.index:
                e["nonci_days_above_q95"] = int(non.loc[p, "days_above_q95"])
        if p in intervals.index:
            e["interval_width_ratio"] = float(intervals.loc[p, "interval_width_ratio"])
        out[p] = e
    concentration_totals = {}
    for r in concentration.itertuples():
        fields = {
            "n_countries": int(r.n_countries),
            "top_country": r.top_country,
            "top_country_share": float(r.top_country_share),
            "top_installer": r.top_installer,
            "top_installer_share": float(r.top_installer_share),
            "top_version": r.top_version,
            "top_version_share": float(r.top_version_share),
        }
        prefix = "" if r.window == "recent" else "base_"
        out[r.package].update({f"{prefix}{key}": value for key, value in fields.items()})
        concentration_totals.setdefault(r.package, {})[r.window] = (
            float(r.total), float(r.top_country_share)
        )
    for package in cands:
        windows = concentration_totals.get(package, {})
        if "recent" in windows and "baseline" in windows:
            increase_share, rest_lift = growth_attribution(
                windows["recent"][0], windows["baseline"][0],
                windows["recent"][1], windows["baseline"][1],
            )
        else:
            increase_share, rest_lift = None, None
        out[package]["top_country_share_of_increase"] = increase_share
        out[package]["rest_lift"] = rest_lift
    _fleet_siblings(out, cands)
    return out


def benchmark(cands, as_of: dt.date, det_share):
    pkgs = list(dict.fromkeys(list(cands) + CLICKHOUSE_PACKAGES + COMPETITOR_PACKAGES))
    d = as_of
    result = llm.sql("competitor_benchmark", f"""
        SELECT t.package AS package, t.growth_28d AS total_growth_28d, n.nonci_growth_28d AS nonci_growth_28d,
               t.avg_daily_28d AS avg_daily_28d
        FROM (SELECT package,
                sumIf(downloads, date > toDate('{d}') - 28) / greatest(sumIf(downloads, date <= toDate('{d}') - 28), 1) - 1 AS growth_28d,
                sumIf(downloads, date > toDate('{d}') - 28) / 28 AS avg_daily_28d
              FROM radar.downloads_daily FINAL
              WHERE package IN ({_q(pkgs)}) AND date > toDate('{d}') - 56 AND date <= '{d}' GROUP BY package) AS t
        LEFT JOIN (SELECT package,
                sumIf(nonci_downloads, date > toDate('{d}') - 28) / greatest(sumIf(nonci_downloads, date <= toDate('{d}') - 28), 1) - 1 AS nonci_growth_28d
              FROM radar.downloads_ci_daily FINAL
              WHERE package IN ({_q(pkgs)}) AND date > toDate('{d}') - 56 AND date <= '{d}' GROUP BY package
              HAVING count() >= 50) AS n ON n.package = t.package
        ORDER BY package""")
    share_lift = det_share[["package", "lift"]].drop_duplicates("package").copy()
    share_lift["share_excess_growth"] = share_lift["lift"].astype(float) - 1
    return result.merge(share_lift[["package", "share_excess_growth"]], on="package", how="left")


def forecast_summary(run_id_live, cands):
    if not run_id_live:
        return {}
    df = llm.sql("forecast_summary", f"""
        SELECT package, kind, round(avg(q50)) AS median_daily, round(avg(q90)) AS q90_daily
        FROM radar.forecasts WHERE run_id = '{run_id_live}' AND package IN ({_q(cands)})
        GROUP BY package, kind""")
    out = {}
    for r in df.itertuples():
        out.setdefault(r.package, {})[r.kind] = {"next28d_median_daily": r.median_daily, "next28d_q90_daily": r.q90_daily}
    return out


def run(request: str = "What should DevRel act on this week?", trigger: str = "manual") -> dict:
    run_id = f"run-{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    lf = llm.lf()
    ch = get_client()
    llm.COST["usd"] = 0.0
    from langfuse import propagate_attributes
    with propagate_attributes(session_id=run_id, trace_name="pip-pip-hooray-weekly", tags=["track4", trigger]), \
         lf.start_as_current_observation(name="orchestrator", as_type="agent", input={"request": request}) as root:
        trace_id = lf.get_current_trace_id()
        lf.set_current_trace_as_public()
        ch.insert("radar.runs", [[run_id, dt.datetime.now().replace(microsecond=0), None, trigger, "", "running", trace_id, None]],
                  column_names=["run_id", "started_at", "finished_at", "trigger", "plan", "status", "langfuse_trace_id", "cost_usd"])

        with lf.start_as_current_observation(name="data_agent", as_type="agent") as data_agent:
            status = data_status()
            shift = ecosystem_shift(int(status["packages_total"]))
            data_agent.update(output={"data_status": json.loads(json.dumps(status, default=str)),
                                      "normalization_note": shift["note"]})
            cats = llm.sql("categories", "SELECT category, count() AS n FROM radar.watchlist GROUP BY category")["category"].tolist()
        as_of = status["last_date"]
        as_of = as_of.date() if hasattr(as_of, "date") else as_of
        plan = llm.chat_json("orchestrator.plan", ORCH_PLAN, json.dumps(
            {"request": request, "data_status": {k: str(v) for k, v in status.items()}, "categories": cats}))
        plan["ecosystem_shift"] = shift
        plan["normalization_note"] = shift["note"]

        with lf.start_as_current_observation(name="forecast_agent", as_type="agent", input=plan) as fa:
            min_days = int(plan.get("min_days_above_q95", 4))
            expected_cutoff = as_of - dt.timedelta(days=7)
            det_total_run, det_total = latest_detection("total", expected_cutoff)
            det_share_run, det_share = latest_detection("share", expected_cutoff)
            cutoff_df = llm.sql("share_detect_cutoff", f"""
                SELECT any(cutoff_date) AS cutoff_date FROM radar.forecasts
                WHERE run_id = '{det_share_run}' AND kind = 'detect_share'""")
            det_share_cutoff = cutoff_df.iloc[0]["cutoff_date"]
            det_share_cutoff = det_share_cutoff.date() if hasattr(det_share_cutoff, "date") else det_share_cutoff
            if det_share_cutoff != expected_cutoff:
                det_share_run = f"det-share-{uuid.uuid4().hex[:8]}"
                forecast.run_forecast(det_share_run, expected_cutoff, "detect_share", "share", horizon=7)
                det_share = forecast.detection_results(det_share_run, source="share", min_days=0)
                det_share_cutoff = expected_cutoff
            share_candidates = det_share[det_share["days_above_q95"] >= min_days]
            focus = plan.get("focus_categories") or cats
            wl = llm.sql("watchlist_focus", f"SELECT package, category FROM radar.watchlist WHERE category IN ({_q(focus)})")
            cat_of = dict(zip(wl.package, wl.category))
            # watchlist (AI/data focus) candidates first, then the biggest movers from the full universe
            ordered = sorted(share_candidates.package, key=lambda p: (p not in cat_of, -float(share_candidates.set_index("package").loc[p, "lift"])))
            cands = ordered[: max(10, int(plan.get("max_candidates", 12)))]
            fa.update(output={"detect_share_run": det_share_run, "detect_total_run": det_total_run,
                              "detect_share_cutoff": str(det_share_cutoff), "candidates": cands,
                              "universe_breakouts": len(share_candidates)})

        with lf.start_as_current_observation(name="data_agent.ci_recovery", as_type="agent"):
            fetched = ensure_ci_split(cands, as_of) if cands else []
        with lf.start_as_current_observation(name="forecast_agent.nonci", as_type="agent") as nonci_agent:
            det_nonci_run, det_nonci = latest_detection("nonci", expected_cutoff)
            if cands:
                live_run = latest_live_run(as_of)
                reused_live = live_run is not None
                if not reused_live:
                    live_run = f"live-{run_id}"
                plan["live_run_id"] = live_run
                plan["live_reused"] = reused_live
                plan["forecast_sql"] = forecast.build_forecast_sql(live_run, as_of, "live_share", "share")
                if not reused_live:
                    forecast.run_forecast(live_run, as_of, "live_total", "total")
                    forecast.run_forecast(live_run, as_of, "live_nonci", "nonci")
                    forecast.run_forecast(live_run, as_of, "live_share", "share")
            else:
                live_run = None
                reused_live = False
            nonci_agent.update(output={"detect_nonci_run": det_nonci_run,
                                       "live_run_id": live_run,
                                       "live_reused": reused_live})

        with lf.start_as_current_observation(name="critic", as_type="evaluator"):
            ev = evidence(cands, det_share, det_total, det_nonci, as_of, live_run) if cands else {}
            crit = llm.chat_json("critic.classify", CRITIC, json.dumps(list(ev.values()))) if ev else {"verdicts": []}
        verdicts = {v["package"]: v for v in crit.get("verdicts", []) if v.get("verdict") in VERDICTS}
        rows = []
        for p, v in verdicts.items():
            rows.append([run_id, p, v["verdict"], v.get("reason", ""), dt.datetime.now().replace(microsecond=0),
                         float(v.get("confidence", 0)), json.dumps(ev.get(p, {})), rule_verdict(ev.get(p, {}))])
        if rows:
            ch.insert("radar.critic_verdicts", rows, column_names=["run_id", "package", "verdict", "reason", "made_at",
                                                                   "confidence", "evidence", "rule_verdict"])
        agree = (
            sum(verdicts.get(p, {}).get("verdict") == rule_verdict(ev[p]) for p in cands) / len(cands)
            if cands else None
        )
        skipped_benchmark = []
        reason_per_package = {}
        benchmark_candidates = []
        for package in cands:
            verdict = verdicts.get(package, {}).get("verdict")
            width = ev.get(package, {}).get("interval_width_ratio")
            if verdict in ("bot_or_ci", "one_off_spike"):
                skipped_benchmark.append(package)
                reason_per_package[package] = f"critic verdict {verdict}"
            elif verdict == "unclear" and width is not None and width > 1.5:
                skipped_benchmark.append(package)
                reason_per_package[package] = f"wide interval_width_ratio={width}"
            else:
                benchmark_candidates.append(package)
        with lf.start_as_current_observation(
            name="orchestrator.route",
            as_type="span",
            input={"candidates": cands, "benchmark_candidates": benchmark_candidates},
        ) as route:
            bench = (
                benchmark(benchmark_candidates, as_of, det_share)
                if plan.get("include_competitor_benchmark", True) and benchmark_candidates else None
            )
            route.update(output={"skipped_benchmark": skipped_benchmark,
                                 "reason_per_package": reason_per_package,
                                 "llm_calls_saved": len(skipped_benchmark)})
        fc = forecast_summary(live_run if cands else None, cands)
        with lf.start_as_current_observation(name="drafter", as_type="agent"):
            payload = [{"package": p, "category": cat_of.get(p, "outside watchlist"), "critic": verdicts[p],
                        "evidence": ev.get(p), "forecast": fc.get(p)} for p in cands if p in verdicts]
            cards = llm.chat_json("drafter.cards", DRAFTER, json.dumps({
                "candidates": payload,
                "benchmark": bench.round(3).to_dict("records") if bench is not None else [],
                "clickhouse_packages": CLICKHOUSE_PACKAGES}, default=str)) if payload else {"cards": []}
        now = dt.datetime.now().replace(microsecond=0)
        act_rows = [[run_id, c["package"], c["action"], c.get("priority", "low"), c.get("reasoning", ""), "pending",
                     dt.datetime(1970, 1, 1), json.dumps(c), trace_id, now, "", verdicts.get(c["package"], {}).get("verdict", "")]
                    for c in cards.get("cards", []) if c.get("action") in ACTIONS]
        if act_rows:
            ch.insert("radar.devrel_actions", act_rows, column_names=["run_id", "package", "action", "priority", "reasoning",
                      "status", "decided_at", "card", "trace_id", "created_at", "decided_by", "critic_verdict"])

        final = llm.chat_json("orchestrator.final", ORCH_FINAL, json.dumps(
            {"verdicts": list(verdicts.values()), "cards": cards.get("cards", [])}))
        briefing = final.get("briefing_markdown", "")
        ch.insert("radar.briefings", [[run_id, now, briefing]], column_names=["run_id", "made_at", "content"])

        pending, total_actions = ch.query(f"""
            SELECT countIf(status = 'pending'), count()
            FROM radar.devrel_actions WHERE run_id = '{run_id}'""").first_row
        lf.score_current_trace(name="human_gate_compliance",
                               value=float(pending / total_actions) if total_actions else 1.0,
                               comment="pending actions divided by total actions")
        if agree is not None:
            lf.score_current_trace(name="rule_vs_llm_agreement", value=agree,
                                   comment="share of candidates with critic verdict equal to deterministic rule")
        result = {"run_id": run_id, "trace_id": trace_id, "trace_url": lf.get_trace_url(trace_id=trace_id), "plan": plan,
                  "detect_share_run": det_share_run, "detect_total_run": det_total_run,
                  "detect_share_cutoff": str(det_share_cutoff), "normalization_note": shift["note"],
                  "candidates": cands, "ci_fetched": fetched, "verdicts": verdicts, "cards": cards.get("cards", []),
                  "briefing": briefing, "cost_usd": round(llm.COST["usd"], 5)}
        root.update(output={"briefing": briefing, "cards": len(act_rows)})
    ch.command(
        """ALTER TABLE radar.runs
           UPDATE finished_at = now(), status = 'done', plan = {plan:String}, cost_usd = {cost:Float64}
           WHERE run_id = {run_id:String} SETTINGS mutations_sync = 2""",
        parameters={"plan": json.dumps(plan, default=str), "cost": llm.COST["usd"], "run_id": run_id},
    )
    lf.flush()
    return result


def decide(run_id: str, package: str, decision: str, by: str = "devrel"):
    """Human gate: pending -> approved/rejected. Scores the run's trace with the human decision."""
    assert decision in ("approved", "rejected")
    ch = get_client()
    ch.command(f"""ALTER TABLE radar.devrel_actions UPDATE status = '{decision}', decided_at = now(), decided_by = '{by}'
                   WHERE run_id = '{run_id}' AND package = '{package.replace("'", "''")}' SETTINGS mutations_sync = 2""")
    trace_id = ch.query(f"""SELECT trace_id FROM radar.devrel_actions
                            WHERE run_id = '{run_id}' AND package = '{package.replace("'", "''")}' LIMIT 1""").first_row[0]
    lf = llm.lf()
    lf.create_score(name="critic_agreement", value=1.0 if decision == "approved" else 0.0, trace_id=trace_id,
                    comment=f"{package}: human={decision}")
    lf.flush()


if __name__ == "__main__":
    import sys
    print(json.dumps(run(" ".join(sys.argv[1:]) or "What should DevRel act on this week?"), indent=2, default=str))
