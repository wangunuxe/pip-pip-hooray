import argparse
import os
from pathlib import Path

import clickhouse_connect
from dotenv import load_dotenv


def get_client():
    load_dotenv()
    return clickhouse_connect.get_client(
        host=os.getenv("CH_HOST", "localhost"),
        port=int(os.getenv("CH_PORT", "8123")),
        username=os.getenv("CH_USER", "default"),
        password=os.getenv("CH_PASSWORD", ""),
        secure=os.getenv("CH_SECURE", "false").strip().lower() in {"1", "true", "yes", "on"},
    )


def init_schema():
    client = get_client()
    schema_path = Path(__file__).parent / "sql" / "schema.sql"
    for statement in schema_path.read_text(encoding="utf-8").split(";"):
        statement = statement.strip()
        if statement:
            client.command(statement)
    return client


def main():
    parser = argparse.ArgumentParser(description="Breakout Radar ClickHouse utilities")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create the radar database and tables")
    args = parser.parse_args()

    if args.command == "init":
        init_schema()
        print("Initialized ClickHouse database and tables: radar")


if __name__ == "__main__":
    main()
