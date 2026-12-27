import pytest

import scan_longterm
import scan_shortterm


@pytest.mark.parametrize("price, expected", [(50, 0.0), (75, 0.5), (100, 1.0), (120, 1.0), (None, None)])
def test_range_position_is_clamped(monkeypatch, price, expected):
    monkeypatch.setattr(scan_longterm, "_metric_cache", {"SPY": {"52WeekHigh": 100, "52WeekLow": 50}})
    assert scan_longterm.get_52w_position("SPY", price) == expected


def test_longterm_report_survives_missing_data():
    row = {"symbol": "SPY", "tracks": "S&P 500", "price": None, "change_pct": None, "position": None}
    report = scan_longterm.build_report([row], [], [], [])
    assert "| **SPY** | S&P 500 | n/a | n/a% | n/a |" in report
    assert "_No market news available._" in report


def mover(ticker, price="1.00", change="10%"):
    return {"ticker": ticker, "price": price, "change_percentage": change, "volume": "1000"}


def test_watchlist_keeps_cheap_gainers_ranked_by_move(monkeypatch):
    monkeypatch.setattr(scan_shortterm, "AV_KEY", "test")
    monkeypatch.setattr(scan_shortterm, "av_get", lambda **params: {
        "top_gainers": [mover("AAA", change="10%"), mover("BBB", change="50%"), mover("RICH", price="90")],
        "most_actively_traded": [mover("AAA"), mover("DOWN", change="-5%"), mover("ABCDW"), mover("X+")],
    })
    assert [r["ticker"] for r in scan_shortterm.get_penny_candidates()] == ["BBB", "AAA"]


def test_watchlist_is_empty_when_the_source_refuses(monkeypatch):
    monkeypatch.setattr(scan_shortterm, "AV_KEY", "test")
    monkeypatch.setattr(scan_shortterm, "av_get", lambda **params: {"Information": "rate limit"})
    assert scan_shortterm.get_penny_candidates() == []


@pytest.mark.parametrize("value, expected", [("999", "999"), ("1500", "1.5K"), (2.5e9, "2.5B"), (None, "n/a")])
def test_humanize(value, expected):
    assert scan_shortterm._humanize(value) == expected
