from datetime import date, timedelta

import pytest

from market_stats import SPARK_POINTS, analyze


def daily(start, closes):
    return [(start + timedelta(days=i), c) for i, c in enumerate(closes)]


def test_one_day_move_uses_the_previous_close():
    stats = analyze(daily(date(2026, 3, 2), [100, 100, 100, 200, 210]))
    assert stats["as_of"] == "2026-03-06"
    assert stats["price"] == 210
    assert stats["perf"]["1d"] == 5.0


def test_range_position_runs_from_low_to_high():
    assert analyze(daily(date(2026, 3, 2), [50, 100, 75]))["wk52_position"] == 0.5
    assert analyze(daily(date(2026, 3, 2), [50, 75, 100]))["wk52_position"] == 1.0


def test_flat_price_has_no_range_position():
    assert analyze(daily(date(2026, 3, 2), [10, 10, 10]))["wk52_position"] is None


def test_period_return_is_missing_when_history_is_too_short():
    perf = analyze(daily(date(2026, 3, 2), list(range(100, 110))))["perf"]
    assert perf["1w"] is not None
    assert perf["1y"] is None


def test_period_return_falls_back_to_the_last_close_before_a_gap():
    # Seven days before the 16th is the 9th, a day without a close: use the 6th.
    series = [(date(2026, 3, 5), 90.0), (date(2026, 3, 6), 100.0),
              (date(2026, 3, 13), 120.0), (date(2026, 3, 16), 150.0)]
    assert analyze(series)["perf"]["1w"] == 50.0


def test_month_to_date_starts_from_the_last_close_of_the_prior_month():
    series = [(date(2026, 1, 29), 90.0), (date(2026, 1, 30), 100.0),
              (date(2026, 2, 2), 105.0), (date(2026, 2, 3), 110.0)]
    assert analyze(series)["perf"]["mtd"] == 10.0


@pytest.mark.parametrize("n", [5, SPARK_POINTS, SPARK_POINTS + 1, 260])
def test_sparkline_keeps_first_and_last_close(n):
    spark = analyze(daily(date(2025, 1, 1), [float(i + 1) for i in range(n)]))["spark"]
    assert len(spark) == min(n, SPARK_POINTS)
    assert (spark[0], spark[-1]) == (1.0, float(n))
