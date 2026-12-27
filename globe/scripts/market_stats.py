"""Statistics shared by every index builder.

Each builder turns a source's daily closes into the same per-stock fields here,
so all datasets mean the same thing to the dashboard and the video.
"""

from __future__ import annotations

from datetime import timedelta

SPARK_POINTS = 30  # downsampled sparkline length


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
    """Price, 52-week range, period returns and sparkline from ascending (date, close)."""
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
        "as_of": cur_date.isoformat(),  # the session this close belongs to
        "price": round(cur, 2),
        "wk52_low": round(low, 2), "wk52_high": round(high, 2),
        "wk52_position": round((cur - low) / (high - low), 3) if high > low else None,
        "perf": {"1d": p1d, "1w": ret(7), "1m": ret(30), "3m": ret(91),
                 "6m": ret(182), "1y": ret(365), "mtd": ret(target=mtd_base)},
        "spark": _downsample(closes, SPARK_POINTS),
    }
