"""Timestral forecasts and backtests, executed inside ClickHouse via the timestral_forecast UDF.

Quantile array order from the UDF: [q01, q05, q10, q50, q90, q95, q99] (1-based in SQL).
"""
import argparse
import datetime as dt
import uuid

from radar.db import get_client

HORIZON = 28
MAX_CONTEXT = 2048
SOURCES = {
    "total": ("radar.downloads_daily", "downloads"),
    "nonci": ("radar.downloads_ci_daily", "nonci_downloads"),
    "share": ("radar.downloads_share_daily", "share_ppm"),
}


def _source(source: str):
    table, col = SOURCES[source]
    final = "" if source == "share" else " FINAL"
    return table, col, final


def _series(source: str, cutoff: dt.date) -> str:
    table, col, final = _source(source)
    return f"""
        SELECT package, arrayMap(t -> toFloat64(t.2), arraySort(groupArray((date, {col})))) AS series
        FROM {table}{final}
        WHERE date <= '{cutoff}' AND date > toDate('{cutoff}') - {MAX_CONTEXT}
        GROUP BY package
        HAVING length(series) >= 56"""


def build_forecast_sql(run_id: str, cutoff: dt.date, kind: str, source: str = "total",
                       model: str = "Timestral-209M", horizon: int = HORIZON) -> str:
    return f"""
        INSERT INTO radar.forecasts
            (run_id, package, made_at, cutoff_date, target_date, model, q10, q50, q90, q95, kind, q05, q99)
        SELECT '{run_id}', package, now(), toDate('{cutoff}'), toDate('{cutoff}') + h, '{model}',
               q[h][3], q[h][4], q[h][5], q[h][6], '{kind}', q[h][2], q[h][7]
        FROM (SELECT package, timestral_forecast(series, {horizon}, '{model}') AS q
              FROM ({_series(source, cutoff)}))
        ARRAY JOIN range(1, {horizon + 1}) AS h
        SETTINGS max_block_size = 256"""


def run_forecast(run_id: str, cutoff: dt.date, kind: str, source: str = "total",
                 model: str = "Timestral-209M", horizon: int = HORIZON) -> int:
    ch = get_client()
    ch.command(build_forecast_sql(run_id, cutoff, kind, source, model, horizon))
    return int(ch.command(f"SELECT uniqExact(package) FROM radar.forecasts WHERE run_id = '{run_id}' AND kind = '{kind}'"))


def detection_results(run_id: str, source: str = "total", min_days: int = 4):
    table, col, final = _source(source)
    kind = f"detect_{source}"
    return get_client().query_df(f"""
        SELECT f.package AS package, countIf(a.v > f.q95) AS days_above_q95, countIf(a.v > f.q99) AS days_above_q99,
               sum(a.v) AS actual_7d, sum(f.q50) AS expected_7d, actual_7d / greatest(expected_7d, 1) AS lift
        FROM (SELECT * FROM radar.forecasts WHERE run_id = '{run_id}' AND kind = '{kind}') AS f
        INNER JOIN (SELECT package, date, toFloat64({col}) AS v FROM {table}{final}) AS a
            ON a.package = f.package AND a.date = f.target_date
        GROUP BY package
        HAVING days_above_q95 >= {min_days}
        ORDER BY lift DESC""")


def max_date(source: str = "total") -> dt.date:
    table, _ = SOURCES[source]
    return dt.date.fromisoformat(str(get_client().command(f"SELECT max(date) FROM {table}")))


def backtest(model: str = "Timestral-209M", source: str = "total", run_id: str | None = None) -> dict:
    """Hold out the last HORIZON days; Timestral vs seasonal-naive (repeat last observed week)."""
    run_id = run_id or f"bt-{source}-{uuid.uuid4().hex[:8]}"
    table, col, final = _source(source)
    cutoff = max_date(source) - dt.timedelta(days=HORIZON)
    kind = f"backtest_{source}"
    n = run_forecast(run_id, cutoff, kind, source, model)
    ch = get_client()
    ch.command(f"""
        INSERT INTO radar.backtest_results
        SELECT f.run_id, f.package, any(f.cutoff_date),
               avg(abs(a.v - f.q50)),
               sum(abs(a.v - f.q50)) / greatest(sum(a.v), 1),
               avg(a.v >= f.q10 AND a.v <= f.q90),
               any(f.model),
               sum(abs(a.v - b.v)) / greatest(sum(a.v), 1),
               count()
        FROM (SELECT *, cutoff_date - 6 + ((dateDiff('day', cutoff_date, target_date) - 1) % 7) AS base_date
              FROM radar.forecasts WHERE run_id = '{run_id}' AND kind = '{kind}') AS f
        INNER JOIN (SELECT package, date, toFloat64({col}) AS v FROM {table}{final}) AS a
            ON a.package = f.package AND a.date = f.target_date
        INNER JOIN (SELECT package, date, toFloat64({col}) AS v FROM {table}{final}) AS b
            ON b.package = f.package AND b.date = f.base_date
        GROUP BY f.run_id, f.package""")
    summary = ch.query(f"""
        SELECT count() AS packages,
               quantileExact(0.5)(wape) AS median_wape,
               quantileExact(0.5)(baseline_wape) AS median_baseline_wape,
               avg(wape < baseline_wape) AS share_beats_baseline,
               avg(coverage_q10_q90) AS mean_coverage_q10_q90
        FROM radar.backtest_results WHERE run_id = '{run_id}'""").named_results().__next__()
    return {"run_id": run_id, "cutoff": str(cutoff), "forecast_packages": n, **summary}


def detect(model: str = "Timestral-209M", source: str = "total", window: int = 7, min_days: int = 4,
           run_id: str | None = None):
    """Forecast from max_date - window; breakout = actual > q95 on >= min_days of the last `window` days
    (compared day by day: daily quantiles are not additive)."""
    run_id = run_id or f"det-{source}-{uuid.uuid4().hex[:8]}"
    cutoff = max_date(source) - dt.timedelta(days=window)
    kind = f"detect_{source}"
    run_forecast(run_id, cutoff, kind, source, model, horizon=window)
    df = detection_results(run_id, source=source, min_days=min_days)
    return run_id, df


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["backtest", "detect", "live"])
    p.add_argument("--source", default="total", choices=list(SOURCES))
    p.add_argument("--model", default="Timestral-209M")
    a = p.parse_args()
    if a.what == "backtest":
        print(backtest(a.model, a.source))
    elif a.what == "detect":
        run_id, df = detect(a.model, a.source)
        print(run_id)
        print(df.to_string())
    else:
        run_id = f"live-{a.source}-{dt.date.today()}"
        print(run_id, run_forecast(run_id, max_date(a.source), f"live_{a.source}", a.source, a.model))


if __name__ == "__main__":
    main()
