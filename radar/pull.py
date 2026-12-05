"""Pull PyPI download series from public ClickPy into our ClickHouse.

All queries go through radar.clickpy.query, which raises on silent truncation.
"""
import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from radar.clickpy import TruncatedResult, query
from radar.watchlist import all_watch_packages, watchlist_rows

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _quote_list(items):
    return ", ".join("'" + p.replace("\\", "\\\\").replace("'", "\\'") + "'" for p in items)


def latest_complete_date() -> dt.date:
    df = query("SELECT max(date) AS d FROM pypi.pypi_downloads_per_day WHERE project = 'numpy'")
    return pd.to_datetime(df["d"].iloc[0]).date() - dt.timedelta(days=1)


def pull_universe(top_n: int = 2000) -> pd.DataFrame:
    """Top-N packages by downloads in the last full calendar month (monthly MV avoids the 1B-row read cap)."""
    df = query(f"""
        SELECT project AS package, sum(count) AS downloads_30d
        FROM pypi.pypi_downloads_per_month
        WHERE month = toStartOfMonth(today()) - INTERVAL 1 MONTH
        GROUP BY project ORDER BY downloads_30d DESC LIMIT {top_n}""")
    missing = sorted(set(all_watch_packages()) - set(df["package"]))
    if missing:
        extra = query(f"""
            SELECT project AS package, sum(count) AS downloads_30d
            FROM pypi.pypi_downloads_per_month
            WHERE month = toStartOfMonth(today()) - INTERVAL 1 MONTH AND project IN ({_quote_list(missing)})
            GROUP BY project""")
        df = pd.concat([df, extra], ignore_index=True)
    df = df.sort_values("downloads_30d", ascending=False).reset_index(drop=True)
    df["rank"] = range(1, len(df) + 1)
    df["snapshot_date"] = dt.date.today()
    return df


def _parse_arr(s):
    return json.loads(s) if isinstance(s, str) else list(s)


def _query_with_split(packages, sql_for_batch):
    try:
        return query(sql_for_batch(packages))
    except TruncatedResult:
        if len(packages) <= 1:
            raise
        midpoint = len(packages) // 2
        return pd.concat(
            [
                _query_with_split(packages[:midpoint], sql_for_batch),
                _query_with_split(packages[midpoint:], sql_for_batch),
            ],
            ignore_index=True,
        )


# ClickPy's `demo` quota is per IP per hour: 60 queries, 20 per normalized query shape,
# 60k result rows, 10B rows read. We therefore return ONE row per package (series packed
# into arrays) and plan raw-table batches against a read budget.
DAILY_BATCH = 300


def pull_daily(packages, since: dt.date, until: dt.date) -> pd.DataFrame:
    frames = []
    for i in range(0, len(packages), DAILY_BATCH):
        batch = packages[i:i + DAILY_BATCH]
        df = _query_with_split(batch, lambda items: f"""
            SELECT package, groupArray(d) AS offs, groupArray(c) AS cnts FROM (
                SELECT project AS package, dateDiff('day', toDate('{since}'), date) AS d, sum(count) AS c
                FROM pypi.pypi_downloads_per_day
                WHERE project IN ({_quote_list(items)}) AND date >= '{since}' AND date <= '{until}'
                GROUP BY package, d)
            GROUP BY package""")
        frames.append(df)
    raw = pd.concat(frames, ignore_index=True)
    days = (until - since).days + 1
    out = []
    for pkg, offs, cnts in raw.itertuples(index=False):
        offs, cnts = np.asarray(_parse_arr(offs), dtype=int), np.asarray(_parse_arr(cnts), dtype=np.int64)
        dense = np.zeros(days, dtype=np.int64)
        dense[offs] = cnts
        first = offs.min()  # series starts at the package's first observed day; later gaps are zero downloads
        dates = pd.date_range(since + dt.timedelta(days=int(first)), until, freq="D").date
        out.append(pd.DataFrame({"package": pkg, "date": dates, "downloads": dense[first:]}))
    return pd.concat(out, ignore_index=True)


CONCENTRATION_BATCH = 25


def pull_concentration(packages, since: dt.date, until: dt.date) -> pd.DataFrame:
    frames = []
    for i in range(0, len(packages), CONCENTRATION_BATCH):
        batch = packages[i:i + CONCENTRATION_BATCH]
        df = _query_with_split(batch, lambda items: f"""
            SELECT package, total, n_countries,
                   arrayMax(bc.2) / total AS top_country_share,
                   bc.1[indexOf(bc.2, arrayMax(bc.2))] AS top_country,
                   arrayMax(bi.2) / total AS top_installer_share,
                   bi.1[indexOf(bi.2, arrayMax(bi.2))] AS top_installer,
                   arrayMax(bv.2) / total AS top_version_share,
                   bv.1[indexOf(bv.2, arrayMax(bv.2))] AS top_version
            FROM (
                SELECT project AS package, sum(count) AS total,
                       sumMap([toString(country_code)], [count]) AS bc,
                       sumMap([installer], [count]) AS bi,
                       sumMap([version], [count]) AS bv,
                       length(bc.1) AS n_countries
                FROM pypi.pypi_downloads_per_day_by_version_by_installer_by_type_by_country
                WHERE project IN ({_quote_list(items)}) AND date >= '{since}' AND date <= '{until}'
                GROUP BY project)""")
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def plan_ci_batches(est_rows: dict, per_query: float, total: float):
    """Greedy batches under a per-query and per-run rows-read budget. Returns (batches, skipped)."""
    batches, cur, cur_rows, used, skipped = [], [], 0, 0, []
    for pkg, rows in est_rows.items():
        if rows > per_query or used + rows > total:
            skipped.append(pkg)
            continue
        if cur_rows + rows > per_query:
            batches.append(cur)
            cur, cur_rows = [], 0
        cur.append(pkg)
        cur_rows += rows
        used += rows
    if cur:
        batches.append(cur)
    return batches, skipped


def pull_ci_split(packages, since: dt.date, until: dt.date, daily: pd.DataFrame,
                  per_query: float = 8e8, total: float = 7e9) -> pd.DataFrame:
    win = daily[(daily["date"] >= since) & (daily["date"] <= until)]
    totals = win.groupby("package")["downloads"].sum()
    est = {p: int(totals.get(p, 0)) * 1.1 for p in packages if p in totals.index}  # 1 raw row per download
    batches, skipped = plan_ci_batches(est, per_query, total)
    if skipped:
        print(f"ci split skipped (over read budget): {skipped}")
    days = (until - since).days + 1
    out = []
    for batch in batches:
        df = _query_with_split(batch, lambda items: f"""
            SELECT package, groupArray(d) AS offs, groupArray(ci_count) AS ci_values,
                   groupArray(nonci_count) AS nonci_values, groupArray(unknown_count) AS unknown_values FROM (
                SELECT project AS package, dateDiff('day', toDate('{since}'), date) AS d,
                       countIf(ci = 'true') AS ci_count, countIf(ci = 'false') AS nonci_count,
                       countIf(ci = 'unknown') AS unknown_count
                FROM pypi.pypi
                WHERE project IN ({_quote_list(items)}) AND date >= '{since}' AND date <= '{until}'
                GROUP BY package, d)
            GROUP BY package""")
        for pkg, offs, ci, nonci, unk in df.itertuples(index=False):
            offs = np.asarray(_parse_arr(offs), dtype=int)
            cols = {}
            for name, vals in (("ci_downloads", ci), ("nonci_downloads", nonci), ("unknown_downloads", unk)):
                dense = np.zeros(days, dtype=np.int64)
                dense[offs] = np.asarray(_parse_arr(vals), dtype=np.int64)
                cols[name] = dense
            out.append(pd.DataFrame({"package": pkg, "date": pd.date_range(since, until, freq="D").date, **cols}))
    return pd.concat(out, ignore_index=True), skipped


def load(table: str, df: pd.DataFrame):
    from radar.db import get_client
    df = df.copy()
    df["loaded_at"] = dt.datetime.now().replace(microsecond=0)
    get_client().insert_df(f"radar.{table}", df)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["universe", "daily", "ci", "concentration", "all"])
    p.add_argument("--top", type=int, default=2000)
    p.add_argument("--since", default="2023-01-01")
    p.add_argument("--until")
    p.add_argument("--ci-since", default="2026-08-01")
    p.add_argument("--window", choices=["recent", "baseline"], default="recent")
    p.add_argument("--packages", nargs="*")
    p.add_argument("--no-db", action="store_true")
    a = p.parse_args()
    DATA_DIR.mkdir(exist_ok=True)
    until = dt.date.fromisoformat(a.until) if a.until else latest_complete_date()
    since = dt.date.fromisoformat(a.since)

    if a.what in ("universe", "all"):
        uni = pull_universe(a.top)
        uni.to_parquet(DATA_DIR / "universe.parquet")
        print(f"universe: {len(uni)} packages (top {a.top} + watchlist extras)")
        if not a.no_db:
            from radar.db import get_client
            get_client().insert_df("radar.universe", uni)
            get_client().insert("radar.watchlist", watchlist_rows(), column_names=["package", "category"])
    if a.what in ("daily", "all"):
        pkgs = a.packages or pd.read_parquet(DATA_DIR / "universe.parquet")["package"].tolist()
        daily = pull_daily(pkgs, since, until)
        daily.to_parquet(DATA_DIR / "downloads_daily.parquet")
        print(f"daily: {len(daily)} rows, {daily['package'].nunique()} packages, {since}..{until}")
        if not a.no_db:
            daily["ci_downloads"] = None
            daily["nonci_downloads"] = None
            daily["source"] = "clickpy.pypi_downloads_per_day"
            load("downloads_daily", daily)
    if a.what in ("ci", "all"):
        pkgs = a.packages or all_watch_packages()
        daily_all = pd.read_parquet(DATA_DIR / "downloads_daily.parquet")
        ci, _ = pull_ci_split(pkgs, dt.date.fromisoformat(a.ci_since), until, daily_all)
        ci.to_parquet(DATA_DIR / "downloads_ci_daily.parquet")
        print(f"ci split: {len(ci)} rows, {ci['package'].nunique()} packages")
        if not a.no_db:
            load("downloads_ci_daily", ci)
    if a.what == "concentration":
        pkgs = a.packages or all_watch_packages()
        concentration = pull_concentration(pkgs, since, until)
        concentration.insert(1, "window", a.window)
        concentration.insert(2, "since", since)
        concentration.insert(3, "until", until)
        if not a.no_db:
            load("concentration", concentration)
        print(
            f"concentration ({a.window}): {len(concentration)} rows, "
            f"{concentration['package'].nunique()} packages, {since}..{until}"
        )


if __name__ == "__main__":
    main()
