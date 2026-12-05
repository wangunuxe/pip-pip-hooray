#!/usr/bin/env python3
"""Export the app's ClickHouse data to portable Parquet files and an archive."""
import argparse
import tarfile
from pathlib import Path

from radar.db import get_client

ROOT = Path(__file__).resolve().parents[1]

QUERIES = {
    "downloads_daily": "SELECT * FROM radar.downloads_daily FINAL",
    "downloads_share_daily": "SELECT * FROM radar.downloads_share_daily",
    "downloads_ci_daily": "SELECT * FROM radar.downloads_ci_daily FINAL",
    "concentration": "SELECT * FROM radar.concentration FINAL",
    "forecasts": """
        SELECT f.* FROM radar.forecasts AS f
        INNER JOIN (
            SELECT kind, argMax(run_id, tuple(made_at, run_id)) AS run_id
            FROM radar.forecasts
            WHERE kind IN ('live_total', 'live_nonci', 'live_share',
                           'detect_total', 'detect_nonci', 'detect_share',
                           'backtest_total', 'backtest_nonci', 'backtest_share')
            GROUP BY kind
        ) AS latest USING (kind, run_id)
    """,
    "backtest_results": """
        SELECT * FROM radar.backtest_results
        WHERE run_id IN (
            SELECT argMax(run_id, tuple(made_at, run_id))
            FROM radar.forecasts
            WHERE kind IN ('backtest_total', 'backtest_nonci', 'backtest_share')
            GROUP BY kind
        )
    """,
    "critic_verdicts": "SELECT * FROM radar.critic_verdicts",
    "briefings": "SELECT * FROM radar.briefings",
    "devrel_actions": "SELECT * FROM radar.devrel_actions",
    "runs": "SELECT * FROM radar.runs",
    "universe": "SELECT * FROM radar.universe",
    "watchlist": "SELECT * FROM radar.watchlist",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "snapshot")
    parser.add_argument("--archive", type=Path, default=ROOT / "data" / "pph_snapshot.tar.gz")
    parser.add_argument("--no-archive", action="store_true")
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    client = get_client()
    for table, sql in QUERIES.items():
        frame = client.query_df(sql)
        path = args.output / f"{table}.parquet"
        frame.to_parquet(path, index=False)
        print(f"{table}: {len(frame):,} rows -> {path}")

    if not args.no_archive:
        args.archive.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(args.archive, "w:gz") as archive:
            for path in sorted(args.output.glob("*.parquet")):
                archive.add(path, arcname=f"snapshot/{path.name}")
        print(f"archive: {args.archive} ({args.archive.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
