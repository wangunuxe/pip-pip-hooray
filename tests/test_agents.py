import pytest

from radar.agents import VERDICTS, _fleet_siblings, rule_verdict


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        (
            {"top_country_share": 0.95, "top_installer_share": 0.97},
            "bot_or_ci",
        ),
        (
            {"ci_split_available": True, "ci_share_7d": 0.6, "nonci_lift": 1.2},
            "bot_or_ci",
        ),
        (
            {
                "top_day_share_7d": 0.41,
                "top_country_share": 0.95,
                "top_installer_share": 0.97,
            },
            "one_off_spike",
        ),
        (
            {
                "ci_split_available": True,
                "ci_share_7d": 0.1,
                "nonci_lift": 1.0,
                "n_countries": 5,
                "top_country_share": 0.3,
                "interval_width_ratio": 1.6,
            },
            "unclear",
        ),
        (
            {
                "ci_split_available": True,
                "ci_share_7d": 0.1,
                "nonci_lift": 1.5,
                "nonci_days_above_q95": 4,
                "n_countries": 216,
                "top_country_share": 0.49,
            },
            "real_growth",
        ),
    ],
)
def test_rule_verdicts(evidence, expected):
    assert rule_verdict(evidence) == expected


def test_rule_verdict_order_and_missing_values():
    assert VERDICTS == ["real_growth", "bot_or_ci", "one_off_spike", "unclear"]
    assert rule_verdict({"interval_width_ratio": 2.0}) == "unclear"
    assert rule_verdict({"ci_split_available": True, "ci_share_7d": 0.8}) == "unclear"


def test_rule_verdict_growth_attribution():
    assert rule_verdict({
        "top_country_share": 0.892,
        "top_installer_share": 0.946,
        "top_country_share_of_increase": 1.007,
        "rest_lift": 0.974,
    }) == "bot_or_ci"
    assert rule_verdict({
        "top_country_share": 0.492,
        "top_installer_share": 0.904,
        "top_country_share_of_increase": 0.345,
        "rest_lift": 2.161,
        "n_countries": 216,
        "ci_split_available": True,
        "nonci_lift": 1.5,
    }) == "real_growth"


def test_fleet_siblings_match_country_installer_and_lift_not_version():
    evidence = {
        "cchardet": {
            "top_country": "US",
            "top_country_share": 0.994,
            "top_installer": "pip",
            "top_installer_share": 0.996,
            "top_version": "2.1.7",
            "lift": 1.542,
        },
        "ansicolors": {
            "top_country": "US",
            "top_country_share": 0.989,
            "top_installer": "pip",
            "top_installer_share": 0.981,
            "top_version": "1.1.8",
            "lift": 1.576,
        },
        "dask-expr": {
            "top_country": "US",
            "top_country_share": 0.988,
            "top_installer": "pip",
            "top_installer_share": 0.986,
            "top_version": "1.1.10",
            "lift": 1.543,
        },
        "different-country": {
            "top_country": "CA",
            "top_country_share": 0.99,
            "top_installer": "pip",
            "top_installer_share": 0.99,
            "lift": 1.55,
        },
        "different-installer": {
            "top_country": "US",
            "top_country_share": 0.99,
            "top_installer": "uv",
            "top_installer_share": 0.99,
            "lift": 1.55,
        },
        "less-concentrated": {
            "top_country": "US",
            "top_country_share": 0.89,
            "top_installer": "pip",
            "top_installer_share": 0.99,
            "lift": 1.55,
        },
        "different-lift": {
            "top_country": "US",
            "top_country_share": 0.99,
            "top_installer": "pip",
            "top_installer_share": 0.99,
            "lift": 1.74,
        },
    }

    _fleet_siblings(evidence, list(evidence))

    assert evidence["cchardet"]["fleet_siblings"] == ["ansicolors", "dask-expr"]
    assert evidence["ansicolors"]["fleet_siblings"] == ["cchardet", "dask-expr"]
