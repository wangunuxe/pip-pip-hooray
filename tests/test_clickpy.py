import json
from unittest.mock import Mock

import pytest

from radar import clickpy


class Response:
    def __init__(self, body, status_code=200, headers=None):
        self.text = body
        self.status_code = status_code
        self.headers = headers or {}


def test_query_raises_when_clickhouse_summary_is_truncated(monkeypatch):
    response = Response(
        "package\nalpha\n",
        headers={
            "X-ClickHouse-Summary": json.dumps(
                {"read_rows": 2, "total_rows_to_read": 5}
            )
        },
    )
    post = Mock(return_value=response)
    monkeypatch.setattr(clickpy.requests, "post", post)

    with pytest.raises(clickpy.TruncatedResult, match="read 2 of 5 rows"):
        clickpy.query("SELECT package FROM packages")

    post.assert_called_once()


def test_query_raises_when_result_hits_row_cap(monkeypatch):
    body = "package\n" + "".join(f"package-{i}\n" for i in range(10_000))
    response = Response(
        body,
        headers={
            "X-ClickHouse-Summary": json.dumps(
                {"read_rows": 10_000, "total_rows_to_read": 10_000}
            )
        },
    )
    post = Mock(return_value=response)
    monkeypatch.setattr(clickpy.requests, "post", post)

    with pytest.raises(clickpy.TruncatedResult, match="result hit 10000 row cap"):
        clickpy.query("SELECT package FROM packages")

    post.assert_called_once()


def test_query_raises_on_quota_error_without_retry(monkeypatch):
    post = Mock(return_value=Response("Code: 201. quota exceeded"))
    monkeypatch.setattr(clickpy.requests, "post", post)

    with pytest.raises(clickpy.QuotaExceeded, match="Code: 201"):
        clickpy.query("SELECT package FROM packages")

    post.assert_called_once()


def test_query_retries_http_503_then_succeeds(monkeypatch):
    summary = {"X-ClickHouse-Summary": json.dumps({"read_rows": 1, "total_rows_to_read": 1})}
    post = Mock(
        side_effect=[
            Response("service unavailable", status_code=503),
            Response("package\nalpha\n", headers=summary),
        ]
    )
    monkeypatch.setattr(clickpy.requests, "post", post)
    monkeypatch.setattr(clickpy.time, "sleep", lambda _: None)

    result = clickpy.query("SELECT package FROM packages")

    assert result["package"].tolist() == ["alpha"]
    assert post.call_count == 2


def test_query_does_not_retry_clickhouse_sql_errors(monkeypatch):
    post = Mock(
        return_value=Response(
            "Code: 184. ILLEGAL_AGGREGATION",
            status_code=500,
            headers={"X-ClickHouse-Exception-Code": "184"},
        )
    )
    monkeypatch.setattr(clickpy.requests, "post", post)

    with pytest.raises(RuntimeError, match="ClickPy error 500"):
        clickpy.query("SELECT invalid")

    post.assert_called_once()
