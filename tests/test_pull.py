import datetime as dt

import pandas as pd

from radar import pull
from radar.clickpy import TruncatedResult


def test_pull_daily_unpacks_arrays_zero_fills_gaps_and_batches(monkeypatch):
    responses = [
        pd.DataFrame(
            [
                {"package": "alpha", "offs": "[1, 3]", "cnts": "[5, 7]"},
                {"package": "beta", "offs": "[0, 2]", "cnts": "[11, 13]"},
            ]
        ),
        pd.DataFrame([{"package": "gamma", "offs": "[3]", "cnts": "[2]"}]),
    ]
    calls = []

    def fake_query(sql):
        calls.append(sql)
        return responses[len(calls) - 1]

    monkeypatch.setattr(pull, "DAILY_BATCH", 2)
    monkeypatch.setattr(pull, "query", fake_query)

    result = pull.pull_daily(
        ["alpha", "beta", "gamma"],
        dt.date(2025, 6, 1),
        dt.date(2025, 6, 5),
    )

    assert len(calls) == 2
    alpha = result[result["package"] == "alpha"].sort_values("date")
    assert alpha["date"].tolist() == [
        dt.date(2025, 6, 2),
        dt.date(2025, 6, 3),
        dt.date(2025, 6, 4),
        dt.date(2025, 6, 5),
    ]
    assert alpha["downloads"].tolist() == [5, 0, 7, 0]

    beta = result[result["package"] == "beta"].sort_values("date")
    assert beta["date"].tolist() == [
        dt.date(2025, 6, 1),
        dt.date(2025, 6, 2),
        dt.date(2025, 6, 3),
        dt.date(2025, 6, 4),
        dt.date(2025, 6, 5),
    ]
    assert beta["downloads"].tolist() == [11, 0, 13, 0, 0]

    gamma = result[result["package"] == "gamma"].sort_values("date")
    assert gamma["date"].tolist() == [dt.date(2025, 6, 4), dt.date(2025, 6, 5)]
    assert gamma["downloads"].tolist() == [2, 0]


def test_plan_ci_batches_respects_query_and_total_budgets():
    batches, skipped = pull.plan_ci_batches(
        {"alpha": 6, "beta": 5, "oversize": 20, "delta": 4, "over_budget": 8},
        per_query=10,
        total=18,
    )

    assert batches == [["alpha"], ["beta", "delta"]]
    assert skipped == ["oversize", "over_budget"]
    estimates = {"alpha": 6, "beta": 5, "delta": 4}
    assert all(sum(estimates[package] for package in batch) <= 10 for batch in batches)
    assert sum(
        estimates[package]
        for batch in batches
        for package in batch
    ) <= 18


def test_pull_concentration_splits_truncated_batches_and_preserves_values(monkeypatch):
    calls = []

    def fake_query(sql):
        calls.append(sql)
        if "alpha', 'beta" in sql:
            raise TruncatedResult("partial read")
        package = "alpha" if "'alpha'" in sql else "beta" if "'beta'" in sql else "gamma"
        return pd.DataFrame([{
            "package": package,
            "total": 100,
            "n_countries": 30,
            "top_country_share": 0.2,
            "top_country": "US",
            "top_installer_share": 0.4,
            "top_installer": "uv",
            "top_version_share": 0.5,
            "top_version": "1.0",
        }])

    monkeypatch.setattr(pull, "CONCENTRATION_BATCH", 2)
    monkeypatch.setattr(pull, "query", fake_query)

    result = pull.pull_concentration(
        ["alpha", "beta", "gamma"],
        dt.date(2026, 8, 1),
        dt.date(2026, 8, 7),
    )

    assert len(calls) == 4
    assert result["package"].tolist() == ["alpha", "beta", "gamma"]
    assert result.loc[0, "top_installer"] == "uv"
    assert result.loc[0, "top_country_share"] == 0.2
