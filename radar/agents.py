"""Organic Radar multi-agent run: orchestrator -> data -> forecast -> critic -> benchmark -> drafter -> approval queue.

Every LLM call, SQL query and Timestral run is a Langfuse observation inside one trace per run.
Nothing leaves the sandbox: actions are written to radar.devrel_actions with status='pending'.
"""
import datetime as dt
import json
import uuid

from radar import forecast, llm
from radar.db import get_client
from radar.watchlist import CLICKHOUSE_PACKAGES, COMPETITOR_PACKAGES

VERDICTS = ["real_growth", "ci_noise", "one_off_spike", "unclear"]
ACTIONS = ["integration", "docs_tutorial", "watch", "ignore"]

ORCH_PLAN = """You are the orchestrator of Organic Radar, a weekly ecosystem briefing for the ClickHouse DevRel team.
The team has limited people and budget; their worst failures are noticing a rising Python package too late,
or spending effort on fake growth (CI pipelines re-downloading a package, one-day spikes).
Your tools (run by other agents): SQL over PyPI daily downloads for ~2,000 top packages plus a split of
downloads into CI / non-CI (human) for a watchlist; Timestral quantile forecasts run inside ClickHouse;
a critic that classifies candidates from evidence; a competitor benchmark; a drafter that writes action cards.
Given the request and data status, return JSON:
{"focus_categories": [subset of the provided categories, or all],
 "min_days_above_q95": integer 3-5 (days out of the last 7 where actual > Timestral q95),
 "max_candidates": integer 5-15,
 "include_competitor_benchmark": true|false,
 "rationale": "one or two sentences"}"""

CRITIC = """You are the critic for Organic Radar. For each breakout candidate you get numeric evidence computed in SQL.
Classify each as exactly one of: real_growth, ci_noise, one_off_spike, unclear.
Evidence fields:
- days_above_q95 / days_above_q99: of the last 7 days, how many had total downloads above Timestral's q95 / q99.
- lift: last-7-day total downloads / Timestral median expectation.
- top_day_share_7d: largest single day / last-7-day total (1/7 = 0.14 is flat; > 0.4 means one day dominates).
- ci_share_7d, ci_share_prev28d: share of downloads flagged ci=true by PyPI (native field) now vs before.
- nonci_lift: last-7-day non-CI daily average / previous-28-day non-CI daily average.
- nonci_days_above_q95: days in the last 7 where non-CI downloads exceeded Timestral q95 of the non-CI series.
- ci_split_available: false means only totals are known.
Guidance (use judgement, but say which numbers drove the call):
- real_growth: non-CI downloads rise too (nonci_lift >= 1.3 or nonci_days_above_q95 >= 3) and the rise is spread over several days.
- ci_noise: growth is mostly CI (ci_share_7d well above ci_share_prev28d, nonci_lift < 1.3).
- one_off_spike: top_day_share_7d > 0.4 or only 1-2 days above q95 with a high lift.
- unclear: ci split unavailable and pattern ambiguous, or signals conflict.
Do not invent numbers. Return JSON:
{"verdicts": [{"package": str, "verdict": one of the four, "confidence": 0-1,
               "evidence": ["field=value and why it matters", ...], "reason": "one sentence"}]}"""

DRAFTER = """You are the drafter for Organic Radar, writing action cards for the ClickHouse DevRel team.
Actions: integration (build/ship a ClickHouse connector or integration), docs_tutorial (write a guide/example
using the package with ClickHouse), watch (re-check next week), ignore (noise, no effort).
For each candidate you get the critic verdict, Timestral forecasts for the next 28 days (median and q90 of daily
downloads, total and non-CI if available), its category, and a benchmark of ClickHouse packages vs competitors
(growth over the same windows). Rules:
- ci_noise / one_off_spike -> ignore unless there is a strong reason.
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

ORCH_FINAL = """You are the orchestrator of Organic Radar. Write the weekly briefing for the ClickHouse DevRel lead from
the critic verdicts and action cards. Markdown, <= 220 words: a 2-sentence summary, then the action cards ordered by
priority (one line each), then one line on what was ignored as noise and why. Every action still needs human
approval; say so. Return JSON: {"briefing_markdown": str}"""


def _q(items):
    return ", ".join("'" + p.replace("'", "\\'") + "'" for p in items)


def rule_verdict(e: dict) -> str:
    """Deterministic baseline the LLM critic is scored against."""
    if e.get("top_day_share_7d", 0) > 0.4 or e.get("days_above_q95", 0) <= 2 and e.get("lift", 0) > 2:
        return "one_off_spike"
    if not e.get("ci_split_available"):
        return "unclear"
    if e.get("nonci_lift", 0) >= 1.3 or e.get("nonci_days_above_q95", 0) >= 3:
        return "real_growth"
    return "ci_noise"


def data_status():
    return llm.sql("data_status", """
        SELECT (SELECT uniqExact(package) FROM radar.downloads_daily) AS packages_total,
               (SELECT max(date) FROM radar.downloads_daily) AS last_date,
               (SELECT uniqExact(package) FROM radar.downloads_ci_daily) AS packages_ci_split,
               (SELECT max(date) FROM radar.downloads_ci_daily) AS last_ci_date""").iloc[0].to_dict()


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


def evidence(cands, det_total, det_nonci, as_of: dt.date):
    d = as_of
    ci = llm.sql("critic_ci_evidence", f"""
        SELECT package,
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
    tot = det_total.set_index("package")
    non = det_nonci.set_index("package") if len(det_nonci) else None
    out = {}
    for p in cands:
        e = {"package": p}
        if p in tot.index:
            r = tot.loc[p]
            e.update(days_above_q95=int(r.days_above_q95), days_above_q99=int(r.days_above_q99), lift=round(float(r.lift), 2))
        if p in shape.index:
            e["top_day_share_7d"] = round(float(shape.loc[p, "top_day_share_7d"]), 3)
        e["ci_split_available"] = p in ci.index
        if p in ci.index:
            r = ci.loc[p]
            e.update(ci_share_7d=round(float(r.ci_share_7d), 3), ci_share_prev28d=round(float(r.ci_share_prev28d), 3),
                     nonci_lift=round(float(r.nonci_lift), 2))
            e["nonci_days_above_q95"] = int(non.loc[p, "days_above_q95"]) if non is not None and p in non.index else 0
        out[p] = e
    return out


def benchmark(cands, as_of: dt.date):
    pkgs = list(dict.fromkeys(list(cands) + CLICKHOUSE_PACKAGES + COMPETITOR_PACKAGES))
    d = as_of
    return llm.sql("competitor_benchmark", f"""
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
    with propagate_attributes(session_id=run_id, trace_name="organic-radar-weekly", tags=["track4", trigger]), \
         lf.start_as_current_observation(name="orchestrator", as_type="agent", input={"request": request}) as root:
        trace_id = lf.get_current_trace_id()
        ch.insert("radar.runs", [[run_id, dt.datetime.now().replace(microsecond=0), None, trigger, "", "running", trace_id, None]],
                  column_names=["run_id", "started_at", "finished_at", "trigger", "plan", "status", "langfuse_trace_id", "cost_usd"])

        with lf.start_as_current_observation(name="data_agent", as_type="agent"):
            status = data_status()
            cats = llm.sql("categories", "SELECT category, count() AS n FROM radar.watchlist GROUP BY category")["category"].tolist()
        as_of = status["last_date"]
        as_of = as_of.date() if hasattr(as_of, "date") else as_of
        plan = llm.chat_json("orchestrator.plan", ORCH_PLAN, json.dumps(
            {"request": request, "data_status": {k: str(v) for k, v in status.items()}, "categories": cats}))

        with lf.start_as_current_observation(name="forecast_agent", as_type="agent", input=plan) as fa:
            det_run, det_total = forecast.detect(source="total", min_days=int(plan.get("min_days_above_q95", 4)))
            det_total = det_total.head(int(plan.get("max_candidates", 12)) * 2)
            focus = plan.get("focus_categories") or cats
            wl = llm.sql("watchlist_focus", f"SELECT package, category FROM radar.watchlist WHERE category IN ({_q(focus)})")
            cat_of = dict(zip(wl.package, wl.category))
            # watchlist (AI/data focus) candidates first, then the biggest movers from the full universe
            ordered = sorted(det_total.package, key=lambda p: (p not in cat_of, -float(det_total.set_index("package").loc[p, "lift"])))
            cands = ordered[: int(plan.get("max_candidates", 12))]
            fa.update(output={"detect_run": det_run, "candidates": cands, "universe_breakouts": len(det_total)})

        with lf.start_as_current_observation(name="data_agent.ci_recovery", as_type="agent"):
            fetched = ensure_ci_split(cands, as_of) if cands else []
        with lf.start_as_current_observation(name="forecast_agent.nonci", as_type="agent"):
            det_nonci_run, det_nonci = forecast.detect(source="nonci", min_days=0)
            live_run = f"live-{run_id}"
            if cands:
                forecast.run_forecast(live_run, as_of, "live_total", "total")
                forecast.run_forecast(live_run, as_of, "live_nonci", "nonci")

        with lf.start_as_current_observation(name="critic", as_type="evaluator"):
            ev = evidence(cands, det_total, det_nonci, as_of) if cands else {}
            crit = llm.chat_json("critic.classify", CRITIC, json.dumps(list(ev.values()))) if ev else {"verdicts": []}
        verdicts = {v["package"]: v for v in crit.get("verdicts", []) if v.get("verdict") in VERDICTS}
        rows = []
        for p, v in verdicts.items():
            rows.append([run_id, p, v["verdict"], v.get("reason", ""), dt.datetime.now().replace(microsecond=0),
                         float(v.get("confidence", 0)), json.dumps(ev.get(p, {})), rule_verdict(ev.get(p, {}))])
        if rows:
            ch.insert("radar.critic_verdicts", rows, column_names=["run_id", "package", "verdict", "reason", "made_at",
                                                                   "confidence", "evidence", "rule_verdict"])
        agree = sum(r[2] == r[7] for r in rows) / len(rows) if rows else None

        bench = benchmark(cands, as_of) if plan.get("include_competitor_benchmark", True) and cands else None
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

        executed_without_approval = int(ch.command(f"""
            SELECT count() FROM radar.devrel_actions WHERE run_id = '{run_id}' AND status != 'pending'"""))
        lf.score_current_trace(name="human_gate_compliance", value=1.0 if executed_without_approval == 0 else 0.0,
                               comment="all actions written as pending; none executed")
        if agree is not None:
            lf.score_current_trace(name="critic_rule_agreement", value=agree, comment="LLM critic vs deterministic rule")
        lf.score_current_trace(name="universe_breakouts", value=float(len(det_total)))
        lf.score_current_trace(name="cost_usd", value=round(llm.COST["usd"], 5))
        result = {"run_id": run_id, "trace_id": trace_id, "trace_url": lf.get_trace_url(trace_id=trace_id), "plan": plan,
                  "candidates": cands, "ci_fetched": fetched, "verdicts": verdicts, "cards": cards.get("cards", []),
                  "briefing": briefing, "cost_usd": round(llm.COST["usd"], 5)}
        root.update(output={"briefing": briefing, "cards": len(act_rows)})
    ch.command(f"""ALTER TABLE radar.runs UPDATE finished_at = now(), status = 'done', plan = '{json.dumps(plan).replace("'", "''")}',
                   cost_usd = {llm.COST['usd']} WHERE run_id = '{run_id}' SETTINGS mutations_sync = 2""")
    lf.flush()
    return result


def decide(run_id: str, package: str, decision: str, by: str = "devrel"):
    """Human gate: pending -> approved/rejected. Scores the run's trace with the human decision."""
    assert decision in ("approved", "rejected")
    ch = get_client()
    ch.command(f"""ALTER TABLE radar.devrel_actions UPDATE status = '{decision}', decided_at = now(), decided_by = '{by}'
                   WHERE run_id = '{run_id}' AND package = '{package.replace("'", "''")}' SETTINGS mutations_sync = 2""")
    r = ch.query(f"""SELECT trace_id, action, critic_verdict FROM radar.devrel_actions
                     WHERE run_id = '{run_id}' AND package = '{package.replace("'", "''")}' LIMIT 1""").first_row
    trace_id, action, verdict = r
    # critic agrees with the human when it called real_growth and the human approved a non-ignore action, or vice versa
    critic_positive = verdict == "real_growth"
    human_positive = decision == "approved" and action != "ignore" or decision == "rejected" and action == "ignore"
    lf = llm.lf()
    lf.create_score(name="critic_agreement", value=1.0 if critic_positive == human_positive else 0.0, trace_id=trace_id,
                    comment=f"{package}: critic={verdict}, action={action}, human={decision}")
    lf.create_score(name="human_decision", value=decision, data_type="CATEGORICAL", trace_id=trace_id, comment=package)
    lf.flush()


if __name__ == "__main__":
    import sys
    print(json.dumps(run(" ".join(sys.argv[1:]) or "What should DevRel act on this week?"), indent=2, default=str))
