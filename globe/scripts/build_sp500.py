#!/usr/bin/env python3
"""Build the S&P 500 dataset for the market-map heatmap (with period performance).

Pipeline (all free tier):
1. Constituents + GICS sector/sub-industry -> datahub constituents.csv (1 bulk call)
2. Per-stock daily history (~1 year)       -> Yahoo Finance via `yfinance`
3. Shares outstanding x close = market cap -> Yahoo Finance via `yfinance`
   From the history we derive: latest price, 52-week close range + position,
   seven period returns (1D/1W/1M/3M/6M/1Y/MTD), and a downsampled sparkline.

Prices came from api.nasdaq.com until 2026-12-17. Since then that host accepts
connections from GitHub's runners but never answers, on every endpoint, so it is
not kept as a fallback: 500 calls that each wait out a timeout take two hours.

Writes ``globe/dashboard/data/sp500.json`` — a flat array the web app groups
Sector -> Sub-Industry -> Stock. Leaves the committed file alone when most names
fail (exit 1) or when there has been no new close since it was built (exit 0).

Env vars:
  RATE_SLEEP   seconds between Yahoo calls (default 0.25)
  LIMIT        cap number of symbols (testing; default all)

Output is mechanical market data for visualization — NOT financial advice.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import time
from collections import Counter
from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yfinance as yf
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from yfinance.exceptions import YFRateLimitError

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - optional locally, absent in CI is fine
    pass

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("build_sp500")

CONSTITUENTS_URL = (
    "https://raw.githubusercontent.com/datasets/"
    "s-and-p-500-companies/main/data/constituents.csv"
)

RATE_SLEEP = float(os.getenv("RATE_SLEEP", "0.25"))
LIMIT = int(os.getenv("LIMIT", "0"))
HTTP_TIMEOUT = 25
# Seconds to wait after each Yahoo rate-limit response, for the whole run. Once
# used up, the run stops asking instead of crawling through 500 refusals.
RATE_LIMIT_PAUSES = (30, 60, 120)
# This many failures in a row means the source is down, not a few bad tickers.
MAX_CONSECUTIVE_FAILURES = 25
# Refuse to overwrite the committed file if fewer than this share of the
# constituents survive — same rule build_ftsemib.py applies.
MIN_KEEP_RATIO = 0.6
# Above this share of names with an unchanged price AND 1D move, there was no new
# close. On a real trading day it is ~0%; after a US holiday it is 100%.
SAME_CLOSE_RATIO = 0.95
SPARK_POINTS = 30  # downsampled sparkline length

NEW_YORK = ZoneInfo("America/New_York")
# Before this, today's daily bar is still a live quote, not a close.
CLOSE_SETTLED = dtime(16, 20)

OUT_PATH = Path(__file__).resolve().parents[1] / "dashboard" / "data" / "sp500.json"


def _session() -> requests.Session:
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=1.0,
                  status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset({"GET"}))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


HTTP = _session()


# --------------------------------------------------------------------------- #
def get_constituents() -> list[dict]:
    r = HTTP.get(CONSTITUENTS_URL, timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    out = [
        {"ticker": row["Symbol"].strip(), "name": row["Security"].strip(),
         "gics_sector": (row.get("GICS Sector") or "Unknown").strip() or "Unknown",
         "gics_sub_industry": (row.get("GICS Sub-Industry") or "Other").strip() or "Other"}
        for row in csv.DictReader(io.StringIO(r.text)) if row.get("Symbol")
    ]
    log.info("Constituents: %d", len(out))
    return out


def load_previous() -> dict[str, dict]:
    """The last committed sp500.json, keyed by ticker. Empty if unreadable."""
    try:
        prev = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {s["ticker"]: s for s in prev if isinstance(s, dict) and s.get("ticker")}


def yahoo_symbol(ticker: str) -> str:
    return ticker.replace(".", "-")  # BRK.B -> BRK-B


class SourceDown(Exception):
    """Yahoo is refusing or failing wholesale; stop asking."""


class Yahoo:
    """Sequential, paced Yahoo calls that give up early when the source is down."""

    def __init__(self):
        self.pauses = list(RATE_LIMIT_PAUSES)
        self.failures = 0

    def call(self, fn, ticker: str):
        """fn(yf.Ticker), or None if this ticker failed."""
        result = None
        while True:
            try:
                result = fn(yf.Ticker(yahoo_symbol(ticker)))
            except YFRateLimitError:
                if not self.pauses:
                    raise SourceDown("rate limited") from None
                pause = self.pauses.pop(0)
                log.warning("Yahoo rate limit at %s - waiting %ds", ticker, pause)
                time.sleep(pause)
                continue
            except Exception as e:  # noqa: BLE001 - one bad ticker is a skip, not a crash
                log.warning("%s failed: %s", ticker, e)
            break
        time.sleep(RATE_SLEEP)
        self.failures = 0 if result is not None else self.failures + 1
        if self.failures >= MAX_CONSECUTIVE_FAILURES:
            raise SourceDown(f"{self.failures} failures in a row")
        return result


def settled_closes(rows, now: datetime):
    """Ascending (date, close), without gaps or today's still-moving bar."""
    today = now.date()
    series = sorted((d, float(c)) for d, c in rows if c == c)  # c != c only for NaN
    if series and series[-1][0] == today and now.time() < CLOSE_SETTLED:
        series.pop()
    return series if len(series) >= 5 else None


def fetch_series(t):
    """~1 year of (date, close) for one yf.Ticker. None on failure."""
    now = datetime.now(NEW_YORK)
    # auto_adjust=False: closes adjusted for splits but not dividends, so the 1D
    # move is the one quoted everywhere, including on ex-dividend days.
    hist = t.history(start=(now.date() - timedelta(days=372)).isoformat(),
                     interval="1d", auto_adjust=False, timeout=HTTP_TIMEOUT)
    if hist is None or hist.empty:
        return None
    return settled_closes(((idx.date(), c) for idx, c in hist["Close"].items()), now)


def fetch_shares(t):
    """Latest shares outstanding for one yf.Ticker. None if Yahoo has none."""
    shares = t.get_shares_full()
    return None if shares is None or shares.empty else float(shares.iloc[-1])


def fetch_all_series(yahoo: Yahoo, names: list[dict]) -> dict[str, list]:
    out = {}
    try:
        for i, c in enumerate(names, 1):
            series = yahoo.call(fetch_series, c["ticker"])
            if series:
                out[c["ticker"]] = series
            if i % 50 == 0:
                log.info("prices %d/%d (kept %d)", i, len(names), len(out))
    except SourceDown as e:
        log.error("Yahoo prices stopped early: %s", e)
    return out


def fetch_marketcaps(yahoo: Yahoo, series: dict[str, list], prev: dict[str, dict]) -> dict[str, float]:
    """Shares outstanding x latest close, or the previous file's cap.

    Caps set tile sizes and index weights and barely move overnight, so an old
    one is a fine stand-in; losing them must never cost us the prices.
    """
    fresh = {}
    try:
        for ticker, closes in series.items():
            shares = yahoo.call(fetch_shares, ticker)
            if shares:
                fresh[ticker] = shares * closes[-1][1]
    except SourceDown as e:
        log.warning("Yahoo share counts stopped early: %s", e)
    old = {t: float(prev[t]["market_cap"]) for t in series
           if t not in fresh and prev.get(t, {}).get("market_cap")}
    log.info("Market caps: %d fresh, %d from the previous file", len(fresh), len(old))
    if len(fresh) < len(series) * MIN_KEEP_RATIO:
        print(f"::warning::Only {len(fresh)}/{len(series)} fresh market caps - reusing "
              f"{len(old)} from the previous run. Prices are not affected.", flush=True)
    return {**old, **fresh}


def same_close(stats: dict[str, dict], prev: dict[str, dict]) -> bool:
    """True if these numbers are the close that is already published."""
    common = [t for t in stats if t in prev]
    same = sum(stats[t]["price"] == prev[t].get("price")
               and stats[t]["perf"]["1d"] == (prev[t].get("perf") or {}).get("1d")
               for t in common)
    return bool(common) and same >= len(common) * SAME_CLOSE_RATIO


def _close_on_or_before(series, target):
    best = None
    for d, c in series:
        if d <= target:
            best = c
        else:
            break
    return best


def _downsample(closes, n):
    """Exactly n evenly spaced points, always including first and last close."""
    if len(closes) <= n:
        return [round(c, 2) for c in closes]
    step = (len(closes) - 1) / (n - 1)
    return [round(closes[round(i * step)], 2) for i in range(n)]


def analyze(series) -> dict:
    closes = [c for _, c in series]
    cur, cur_date = closes[-1], series[-1][0]
    low, high = min(closes), max(closes)

    def ret(days=None, target=None):
        if target is None:
            target = cur_date - timedelta(days=days)
        base = _close_on_or_before(series, target)
        return round((cur - base) / base * 100, 2) if base and base > 0 else None

    p1d = round((cur - closes[-2]) / closes[-2] * 100, 2) if len(closes) >= 2 and closes[-2] > 0 else None
    mtd_base = cur_date.replace(day=1) - timedelta(days=1)  # last close of prior month
    return {
        "price": round(cur, 2),
        "wk52_low": round(low, 2), "wk52_high": round(high, 2),
        "wk52_position": round((cur - low) / (high - low), 3) if high > low else None,
        "perf": {"1d": p1d, "1w": ret(7), "1m": ret(30), "3m": ret(91),
                 "6m": ret(182), "1y": ret(365), "mtd": ret(target=mtd_base)},
        "spark": _downsample(closes, SPARK_POINTS),
    }


# --------------------------------------------------------------------------- #
def main() -> None:
    names = get_constituents()
    if LIMIT:
        names = names[:LIMIT]
    prev = load_previous()
    yahoo = Yahoo()

    series = fetch_all_series(yahoo, names)
    if series:
        # A name whose last bar is older than everyone else's (halted, acquired,
        # not updated yet) would show an old move as today's. Leave it out.
        session = Counter(s[-1][0] for s in series.values()).most_common(1)[0][0]
        off = sorted(t for t, s in series.items() if s[-1][0] != session)
        if off:
            log.warning("No %s close, skipped: %s", session, ", ".join(off))
        series = {t: s for t, s in series.items() if t not in off}
        log.info("Session: %s (%d names)", session, len(series))

    if len(series) < len(names) * MIN_KEEP_RATIO:
        # Keep the committed file rather than publish a half-empty heatmap: on
        # 2026-12-18 this wrote "[]", which emptied the live dashboard and made
        # the morning video abort. Exiting non-zero opens globe.yml's issue.
        msg = (f"Only {len(series)}/{len(names)} S&P 500 names have prices - "
               f"refusing to overwrite existing data")
        log.error(msg)
        print(f"::error::{msg}", flush=True)
        raise SystemExit(1)

    stats = {t: analyze(s) for t, s in series.items()}
    if same_close(stats, prev):
        # US holiday, or a second run in one night. Rewriting the file would
        # still change it (the 1-year window slides), and that fresh commit
        # tells the morning video there is a new close to recap.
        log.info("No new close since the committed file - leaving it as is")
        print(f"::notice::S&P 500: no new close since the last refresh ({session})", flush=True)
        return

    caps = fetch_marketcaps(yahoo, series, prev)
    out = [{**c, "market_cap": caps[c["ticker"]], **stats[c["ticker"]]}
           for c in names if c["ticker"] in stats and c["ticker"] in caps]
    if len(out) < len(names) * MIN_KEEP_RATIO:
        msg = f"Only {len(out)}/{len(names)} S&P 500 names have a market cap - refusing to overwrite existing data"
        log.error(msg)
        print(f"::error::{msg}", flush=True)
        raise SystemExit(1)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    missing = [c["ticker"] for c in names if c["ticker"] not in {s["ticker"] for s in out}]
    if missing:
        log.warning("Skipped: %s", ", ".join(missing))
    log.info("Wrote %s (%d names, %d skipped)", OUT_PATH, len(out), len(missing))
    print(f"✓ S&P 500 map data -> {OUT_PATH} ({len(out)} names, {session} close)")


if __name__ == "__main__":
    main()
