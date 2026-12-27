"""The S&P 500 builder against a fake Yahoo: what it publishes, and when it refuses."""

import json
from datetime import date, datetime, timedelta

import pandas as pd
import pytest
from yfinance.exceptions import YFRateLimitError

import build_sp500 as builder

TICKERS = [f"T{i:03d}" for i in range(98)] + ["BRK.B", "BF.B"]
THURSDAY = date(2026, 12, 24)
EVENING = datetime(2026, 12, 24, 22, 0)


class FakeYahoo:
    """Stands in for yf.Ticker. Prices depend only on the ticker and the day."""

    def __init__(self):
        self.last_bar = THURSDAY
        self.calls = 0
        self.rate_limits = 0        # refuse this many calls, then recover
        self.no_prices = set()
        self.behind = set()         # tickers whose last bar is a week old
        self.shares_refused = False

    def __call__(self, symbol):
        return FakeTicker(self, symbol)


class FakeTicker:
    def __init__(self, yahoo, symbol):
        self.yahoo, self.symbol = yahoo, symbol

    def history(self, start, interval, auto_adjust, timeout):
        self.yahoo.calls += 1
        if self.yahoo.rate_limits:
            self.yahoo.rate_limits -= 1
            raise YFRateLimitError()
        if self.symbol in self.yahoo.no_prices:
            return pd.DataFrame()
        end = self.yahoo.last_bar - timedelta(days=7 if self.symbol in self.yahoo.behind else 0)
        days = pd.bdate_range(start, end, tz="America/New_York")
        seed = sum(map(ord, self.symbol))
        return pd.DataFrame({"Close": [100 + (d.toordinal() * seed) % 97 for d in days]}, index=days)

    def get_shares_full(self):
        self.yahoo.calls += 1
        if self.yahoo.shares_refused:
            raise YFRateLimitError()
        return pd.Series([1, 1_000_000])


@pytest.fixture
def yahoo(monkeypatch, tmp_path):
    fake = FakeYahoo()
    monkeypatch.setattr(builder.yf, "Ticker", fake)
    monkeypatch.setattr(builder.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(builder, "OUT_PATH", tmp_path / "sp500.json")
    monkeypatch.setattr(builder, "get_constituents", lambda: [
        {"ticker": t, "name": t, "gics_sector": "Sector", "gics_sub_industry": "Industry"} for t in TICKERS])
    set_clock(monkeypatch, EVENING)
    return fake


def set_clock(monkeypatch, moment):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.replace(tzinfo=tz)
    monkeypatch.setattr(builder, "datetime", Clock)


def published():
    return {s["ticker"]: s for s in json.loads(builder.OUT_PATH.read_text())}


def test_publishes_every_name(yahoo):
    builder.main()
    data = published()
    assert list(data) == TICKERS
    assert data["BRK.B"]["market_cap"] == data["BRK.B"]["price"] * 1_000_000


def test_share_class_symbols_use_yahoo_spelling():
    assert builder.yahoo_symbol("BRK.B") == "BRK-B"


def test_holiday_leaves_the_file_untouched(yahoo, monkeypatch):
    builder.main()
    before = builder.OUT_PATH.read_bytes()
    set_clock(monkeypatch, EVENING + timedelta(days=1))  # Christmas: no new bar
    builder.main()
    assert builder.OUT_PATH.read_bytes() == before


def test_new_close_is_published(yahoo, monkeypatch):
    builder.main()
    before = builder.OUT_PATH.read_bytes()
    yahoo.last_bar = date(2026, 12, 28)
    set_clock(monkeypatch, datetime(2026, 12, 28, 22, 0))
    builder.main()
    assert builder.OUT_PATH.read_bytes() != before


def test_mid_session_price_is_not_a_close():
    rows = [(date(2026, 12, d), 100.0 + d) for d in (17, 18, 21, 22, 23, 24)]
    during = builder.settled_closes(rows, datetime(2026, 12, 24, 11, 30))
    after = builder.settled_closes(rows, datetime(2026, 12, 24, 18, 0))
    assert during[-1][0] == date(2026, 12, 23)
    assert after[-1][0] == date(2026, 12, 24)


def test_missing_closes_are_dropped():
    rows = [(date(2026, 12, d), 100.0) for d in (16, 17, 18, 21, 22)] + [(date(2026, 12, 23), float("nan"))]
    assert builder.settled_closes(rows, EVENING)[-1][0] == date(2026, 12, 22)


def test_name_without_the_latest_close_is_left_out(yahoo):
    yahoo.behind = {"T000"}
    builder.main()
    assert "T000" not in published()
    assert len(published()) == len(TICKERS) - 1


def test_short_rate_limit_is_waited_out(yahoo):
    yahoo.rate_limits = 2
    builder.main()
    assert len(published()) == len(TICKERS)


@pytest.mark.parametrize("previous", ["[]", '[{"ticker": "T000", "market_cap": 1.0}]'])
def test_long_rate_limit_stops_early_and_keeps_the_file(yahoo, previous):
    builder.OUT_PATH.write_text(previous)
    yahoo.rate_limits = 10_000
    with pytest.raises(SystemExit) as stop:
        builder.main()
    assert stop.value.code == 1
    assert builder.OUT_PATH.read_text() == previous
    assert yahoo.calls == len(builder.RATE_LIMIT_PAUSES) + 1


def test_dead_source_stops_after_a_run_of_failures(yahoo):
    yahoo.no_prices = {builder.yahoo_symbol(t) for t in TICKERS}
    with pytest.raises(SystemExit):
        builder.main()
    assert yahoo.calls == builder.MAX_CONSECUTIVE_FAILURES
    assert not builder.OUT_PATH.exists()


def test_too_few_names_are_refused(yahoo):
    yahoo.no_prices = set(TICKERS[1::2])  # every other name: never a long run of failures
    with pytest.raises(SystemExit):
        builder.main()
    assert not builder.OUT_PATH.exists()


def test_previous_market_caps_fill_in_when_shares_are_refused(yahoo):
    builder.OUT_PATH.write_text(json.dumps([{"ticker": t, "market_cap": 5.0} for t in TICKERS]))
    yahoo.shares_refused = True
    builder.main()
    assert {s["market_cap"] for s in published().values()} == {5.0}
