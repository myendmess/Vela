# Market map

An interactive heatmap of stock indexes, and a globe to choose between them. Stocks are
grouped by sector and industry, sized by market cap and colored by return over the
selected period.

**Live:** [dashboard](https://myendmess.github.io/Vela/globe/dashboard/) ·
[globe](https://myendmess.github.io/Vela/globe/)

## Layout

| Path | What it is |
|---|---|
| `scripts/build_sp500.py`, `scripts/build_ftsemib.py` | One builder per index: download, check, write JSON |
| `scripts/market_stats.py` | Returns, 52-week range and sparkline, shared by every builder |
| `dashboard/data/*.json` | Generated datasets, refreshed Mon–Fri by [`globe.yml`](../.github/workflows/globe.yml) |
| `data/ftsemib_universe.csv` | FTSE MIB constituents, refreshed from Wikipedia on each run |
| `data/vwce.json` | Country weights of the VWCE fund for the globe's world view, maintained by hand |
| `indexes.json` | Registry of every index, live or planned |
| `index.html`, `dashboard/index.html`, `app/` | **Built files.** The source is in [`../web/`](../web/) |

## Data

| Field | S&P 500 | FTSE MIB |
|---|---|---|
| Constituents and sectors | [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies) (GICS) | Wikipedia, with labels kept in the CSV |
| Daily closes, one year | Yahoo Finance via `yfinance` | Yahoo Finance via `yfinance` |
| Market cap | Shares outstanding × close | Yahoo Finance |

No source needs a key. Each stock is one record:

```jsonc
{
  "ticker": "MSFT", "name": "Microsoft",
  "gics_sector": "Information Technology", "gics_sub_industry": "Systems Software",
  "as_of": "2026-12-24",                       // session of the close
  "price": 466.63, "market_cap": 3465285200060,
  "wk52_low": 352.83, "wk52_high": 555.8,
  "wk52_position": 0.561,                      // 0 = 52-week low, 1 = high
  "perf": { "1d": 1.4, "1w": 6.25, "1m": -5.95, "3m": -6.29, "6m": 32.25, "1y": -4.38, "mtd": -4.22 },  // percent
  "spark": [ /* up to 30 closes across the year */ ]
}
```

[`tests/test_data_contract.py`](../tests/test_data_contract.py) checks the committed
files against this shape.

**S&P 500 closes** are adjusted for splits but not for dividends, so the one-day move
matches the quoted one. FTSE MIB closes are also adjusted for dividends.

**Quality rules.** Both builders refuse to replace the dataset when fewer than 60% of
names load. The S&P 500 builder, which feeds the daily recap, also ignores prices from an
open session, leaves the file alone when there is no new close, reuses previous market
caps when share counts are unavailable, and stops early when the source is down.

**Why not NASDAQ's API?** It was the S&P 500 source until 17 December 2026, when it
stopped answering requests from GitHub's servers.

## Add an index

1. Write `scripts/build_<index>.py`. Copy `build_ftsemib.py` and reuse `market_stats.analyze`.
2. Add a build step to `globe.yml`.
3. In `indexes.json`, set the entry to `"status": "live"` and add its `file`, `path` and
   currency (`cur`).

The navigation, breadcrumbs, globe highlights and data tests all read the registry, so
nothing else changes. Good next candidates on the same source: DAX 40 (`.DE`),
CAC 40 (`.PA`) and FTSE 100 (`.L`).

## Change the frontend

```bash
cd web
npm ci
npm run dev      # serves the real datasets from globe/
npm run build    # writes globe/index.html, globe/dashboard/index.html and globe/app/
```

Commit the build output with the source change. GitHub Pages publishes `main` as it is,
with no build step of its own.
