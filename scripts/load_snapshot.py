#!/usr/bin/env python3
"""Create the radar schema and load a Parquet snapshot using ClickHouse HTTP."""
import argparse
import os
import re
from pathlib import Path

import clickhouse_connect
import pandas as pd
import pyarrow.parquet as parquet

ROOT = Path(__file__).resolve().parents[1]
TABLES = [
    "watchlist",
    "universe",
    "downloads_daily",
    "downloads_ci_daily",
    "concentration",
    "forecasts",
    "backtest_results",
    "runs",
    "critic_verdicts",
    "briefings",
    "devrel_actions",
]


def connect():
    return clickhouse_connect.get_client(
        host=os.getenv("CLICKHOUSE_HOST", "localhost"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        username=os.getenv("CLICKHOUSE_USER", "default"),
        password=os.getenv("CLICKHOUSE_PASSWORD", ""),
    )


def create_schema(client, database="radar"):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", database):
        raise ValueError(f"Invalid ClickHouse database name: {database!r}")
    schema_path = ROOT / "radar" / "sql" / "schema.sql"
    schema = schema_path.read_text(encoding="utf-8")
    schema = schema.replace(
        "CREATE DATABASE IF NOT EXISTS radar",
        f"CREATE DATABASE IF NOT EXISTS {database}",
    )
    schema = re.sub(r"\bradar\.", f"{database}.", schema)
    for statement in schema.split(";"):
        statement = statement.strip()
        if statement:
            client.command(statement)


def load_snapshot(client, directory, database="radar"):
    directory = Path(directory)
    for table in TABLES:
        path = directory / f"{table}.parquet"
        if not path.is_file():
            raise FileNotFoundError(f"Snapshot is missing {path}")
        frame = pd.read_parquet(path)
        if len(frame):
            client.insert_df(f"{database}.{table}", frame)
        print(f"{database}.{table}: loaded {len(frame):,} rows")

    share_path = directory / "downloads_share_daily.parquet"
    if not share_path.is_file():
        raise FileNotFoundError(f"Snapshot is missing {share_path}")
    share_rows = parquet.ParquetFile(share_path).metadata.num_rows
    print(
        f"{database}.downloads_share_daily: view recreated from downloads_daily "
        f"(exported share rows: {share_rows:,})"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=ROOT / "data" / "snapshot")
    parser.add_argument("--database", default="radar")
    args = parser.parse_args()
    client = connect()
    create_schema(client, args.database)
    load_snapshot(client, args.snapshot, args.database)
    print(f"Snapshot loaded into {args.database} via ClickHouse HTTP.")


if __name__ == "__main__":
    main()
