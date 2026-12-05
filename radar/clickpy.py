"""Safe client for the public ClickPy endpoint (user `demo`).

The demo user runs with read_overflow_mode=break, max_rows_to_read=1e9,
max_result_rows=10000 and max_execution_time=60. Over-limit queries do NOT
error: they silently return partial results. Every query here checks the
X-ClickHouse-Summary header and raises TruncatedResult instead.
"""
import io
import json
import time

import pandas as pd
import requests

URL = "https://sql-clickhouse.clickhouse.com/"
MAX_RESULT_ROWS = 10_000


class QuotaExceeded(RuntimeError):
    """ClickPy demo quota is per IP per hour; retrying only burns more of it."""


class TruncatedResult(RuntimeError):
    pass


def query(sql: str, retries: int = 3) -> pd.DataFrame:
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.post(
                URL,
                params={"user": "demo", "default_format": "TSVWithNames"},
                data=sql.encode(),
                timeout=90,
            )
        except requests.RequestException as e:
            last_err = e
            time.sleep(2 * (attempt + 1))
            continue
        if "QUOTA_EXCEEDED" in resp.text[:2000] or "Code: 201." in resp.text[:2000]:
            raise QuotaExceeded(resp.text[:300])
        if "X-ClickHouse-Exception-Code" in resp.headers:
            raise RuntimeError(f"ClickPy error {resp.status_code}: {resp.text[:500]}")
        if resp.status_code == 429 or resp.status_code >= 500:
            last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code != 200:
            raise RuntimeError(f"ClickPy error {resp.status_code}: {resp.text[:500]}")
        summary = json.loads(resp.headers.get("X-ClickHouse-Summary", "{}"))
        read_rows = int(summary.get("read_rows", 0))
        total_rows = int(summary.get("total_rows_to_read", 0))
        if total_rows and read_rows < total_rows:
            raise TruncatedResult(f"read {read_rows} of {total_rows} rows")
        df = pd.read_csv(io.StringIO(resp.text), sep="\t", keep_default_na=False, na_values=[], dtype={"project": str, "package": str})
        if len(df) >= MAX_RESULT_ROWS:
            raise TruncatedResult(f"result hit {MAX_RESULT_ROWS} row cap")
        return df
    raise RuntimeError(f"ClickPy query failed after {retries} attempts: {last_err}")
