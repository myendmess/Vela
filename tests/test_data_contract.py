"""The committed datasets must match what the dashboard and the video read."""

import json
from pathlib import Path

import pytest

GLOBE = Path(__file__).resolve().parents[1] / "globe"
REGISTRY = json.loads((GLOBE / "indexes.json").read_text(encoding="utf-8"))
LIVE = {k: v for k, v in REGISTRY.items() if v["status"] == "live"}
FIELDS = {"ticker", "name", "gics_sector", "gics_sub_industry", "market_cap", "price",
          "wk52_low", "wk52_high", "wk52_position", "perf", "spark"}
PERIODS = {"1d", "1w", "1m", "3m", "6m", "1y", "mtd"}


@pytest.mark.parametrize("index", LIVE)
def test_live_dataset(index):
    entry = LIVE[index]
    assert entry["path"] and entry["cur"]
    rows = json.loads((GLOBE / "dashboard" / entry["file"]).read_text(encoding="utf-8"))
    tickers = [r["ticker"] for r in rows]
    assert rows and len(tickers) == len(set(tickers))
    for r in rows:
        # as_of joins FIELDS once both committed files have been rebuilt with it
        assert set(r) - {"as_of"} == FIELDS, r["ticker"]
        assert set(r["perf"]) == PERIODS, r["ticker"]
        assert r["market_cap"] > 0 and r["wk52_low"] <= r["price"] <= r["wk52_high"], r["ticker"]


def test_registry_entries_are_complete():
    for index, entry in REGISTRY.items():
        assert entry["label"] and entry["status"] in {"live", "soon"}, index
        assert entry["scope"]["type"] in {"country", "region", "world"}, index
