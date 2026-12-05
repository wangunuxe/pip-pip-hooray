"""Deterministic evidence rules shared by the agent pipeline and UI."""
import math


def growth_attribution(recent_total, baseline_total, recent_top_share, baseline_top_share):
    try:
        recent_total, baseline_total, recent_top_share, baseline_top_share = map(
            float, (recent_total, baseline_total, recent_top_share, baseline_top_share)
        )
    except (TypeError, ValueError):
        return None, None
    if not all(math.isfinite(v) for v in (
        recent_total, baseline_total, recent_top_share, baseline_top_share
    )):
        return None, None

    recent_daily = recent_total / 7
    baseline_daily = baseline_total / 28
    top_country_share_of_increase = None
    if recent_daily > baseline_daily:
        top_country_share_of_increase = (
            recent_daily * recent_top_share - baseline_daily * baseline_top_share
        ) / (recent_daily - baseline_daily)
    baseline_rest = baseline_daily * (1 - baseline_top_share)
    rest_lift = None
    if baseline_rest > 0:
        recent_rest = recent_daily * (1 - recent_top_share)
        rest_lift = recent_rest / baseline_rest
    return (
        round(top_country_share_of_increase, 3) if top_country_share_of_increase is not None else None,
        round(rest_lift, 3) if rest_lift is not None else None,
    )


def rule_verdict(e: dict) -> str:
    """Deterministic baseline the LLM critic is scored against."""
    def number(key):
        try:
            value = float(e[key])
        except (KeyError, TypeError, ValueError):
            return None
        return value if math.isfinite(value) else None

    top_day_share = number("top_day_share_7d")
    if top_day_share is not None and top_day_share > 0.4:
        return "one_off_spike"
    country_share = number("top_country_share")
    installer_share = number("top_installer_share")
    if country_share is not None and country_share >= 0.9 and installer_share is not None and installer_share >= 0.95:
        return "bot_or_ci"
    country_increase = number("top_country_share_of_increase")
    rest_lift = number("rest_lift")
    if country_increase is not None and country_increase >= 0.9 and rest_lift is not None and rest_lift < 1.2:
        return "bot_or_ci"
    ci_share = number("ci_share_7d")
    nonci_lift = number("nonci_lift")
    if e.get("ci_split_available") is True and ci_share is not None and ci_share >= 0.5 and nonci_lift is not None and nonci_lift < 1.3:
        return "bot_or_ci"
    interval_width_ratio = number("interval_width_ratio")
    if interval_width_ratio is not None and interval_width_ratio > 1.5:
        return "unclear"
    n_countries = number("n_countries")
    nonci_days = number("nonci_days_above_q95")
    ci_supports_growth = (
        e.get("ci_split_available") is False
        or nonci_lift is not None and nonci_lift >= 1.3
        or nonci_days is not None and nonci_days >= 3
    )
    if (
        n_countries is not None and n_countries >= 30
        and country_share is not None and country_share < 0.9
        and ci_supports_growth
    ):
        return "real_growth"
    return "unclear"
