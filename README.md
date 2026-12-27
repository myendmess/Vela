<p align="center">
  <img src="assets/banner.jpg" alt="Vela" width="600">
</p>

<p align="center">
  <b>Market data pipelines that run themselves: an interactive index heatmap, daily research reports, and an automated video recap of each US close.</b>
</p>

<p align="center">
  <a href="https://github.com/myendmess/Vela/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/myendmess/Vela/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white"></a>
  <a href="https://github.com/myendmess/Vela/actions/workflows/globe.yml"><img alt="Market data refresh" src="https://img.shields.io/github/actions/workflow/status/myendmess/Vela/globe.yml?label=market%20data&logo=githubactions&logoColor=white"></a>
  <a href="https://github.com/myendmess/Vela/actions/workflows/daily-video.yml"><img alt="Daily recap" src="https://img.shields.io/github/actions/workflow/status/myendmess/Vela/daily-video.yml?label=daily%20recap&logo=githubactions&logoColor=white"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/myendmess/Vela?color=blue"></a>
</p>

<p align="center">
  <a href="https://myendmess.github.io/Vela/globe/dashboard/"><b>Live dashboard</b></a> ·
  <a href="https://myendmess.github.io/Vela/globe/"><b>Globe</b></a> ·
  <a href="https://www.youtube.com/playlist?list=PLL21YW0NJPng"><b>Daily recaps</b></a> ·
  <a href="reports/"><b>Reports</b></a>
</p>

<a href="https://myendmess.github.io/Vela/globe/dashboard/"><img src="assets/dashboard.png" alt="S&P 500 heatmap grouped by sector and industry, with Microsoft selected in the side panel"></a>

## What it does

| Pipeline | Schedule (UTC) | Source | Output |
|---|---|---|---|
| [Market map](.github/workflows/globe.yml) | Mon–Fri 23:00 | Yahoo Finance | S&P 500 and FTSE MIB datasets behind the [dashboard](https://myendmess.github.io/Vela/globe/dashboard/) |
| [Daily recap](.github/workflows/daily-video.yml) | Tue–Sat 06:00 | Market map data, Finnhub news | A rendered and published [YouTube Short](https://www.youtube.com/playlist?list=PLL21YW0NJPng) |
| [Long-term scan](.github/workflows/scan-longterm.yml) | Mon–Fri 22:00 | Finnhub | ETF and index report in [`reports/longterm/`](reports/longterm/) |
| [Short-term watchlist](.github/workflows/scan-shortterm.yml) | Mon–Fri 11:00 | Alpha Vantage | Small-cap momentum report in [`reports/shortterm/`](reports/shortterm/) |

Everything runs on GitHub Actions and GitHub Pages with free-tier data. There is no
server, no database and no API key in the browser.

## How it works

```mermaid
flowchart LR
    Y["Yahoo Finance"] --> B["Dataset builders<br/>(Python)"]
    B -->|"quality checks"| J["JSON datasets<br/>in Git"]
    J --> W["Dashboard and globe<br/>(Svelte, ECharts, MapLibre)"]
    J --> V["Recap builder<br/>(Node.js, ffmpeg)"]
    F["Finnhub"] --> V
    V --> YT["YouTube"]
    F --> S["Scanners<br/>(Python)"]
    A["Alpha Vantage"] --> S
    S --> R["Markdown reports<br/>in Git"]
```

Git is the data store. Each run commits its output, so every published number has a
date, a history and the code version that produced it.

## Built for unreliable data

Free market data fails often, and a wrong number is worse than a missing one. The
S&P 500 pipeline is designed around that:

- **It refuses bad data.** If fewer than 60% of the constituents load, the run fails,
  the last good dataset stays live, and an issue is opened automatically.
- **It only publishes closes.** Scheduled runs can start hours late, during the next
  session. A price that is still moving is dropped, and a stock without the latest close
  is left out rather than shown with an old move.
- **It knows when nothing happened.** On a market holiday the dataset is left
  untouched, so the recap does not report the same close twice.
- **It says how old the data is.** Each record carries the session it belongs to, and
  the dashboard shows that date instead of the time of the last deployment.
- **It gives up early.** Rate limits are waited out a few times, then the run stops.

These rules came from real incidents. In December 2026 the previous price source stopped
answering GitHub's servers. The first failed run published an empty map, which led to the
refusal rule, the automatic alert and the move to a new source. Each rule is covered in
[`tests/test_build_sp500.py`](tests/test_build_sp500.py).

## Repository layout

```
├── globe/              Published site and its data (served by GitHub Pages)
│   ├── scripts/        Dataset builders, one per index, with shared statistics
│   ├── dashboard/data/ Generated datasets
│   ├── indexes.json    Registry of every index the site knows about
│   └── app/            Built frontend (generated from web/, do not edit)
├── web/                Frontend source (Svelte, Tailwind, Vite)
├── video/              Daily recap: content, renderer, uploader and their tests
├── scripts/            Report scanners
├── reports/            Dated reports, one folder per month
├── tests/              Python tests and dataset checks
└── .github/workflows/  Four scheduled pipelines and CI
```

More detail: [market map](globe/README.md) · [daily recap](video/README.md) ·
[contributing](CONTRIBUTING.md) · [security](SECURITY.md)

## Run it locally

Requires Python 3.11+ and Node.js 22+. The renderer also needs ffmpeg and the
Montserrat font.

```bash
pip install -r requirements-dev.txt
ruff check . && pytest                         # Python checks
LIMIT=20 python globe/scripts/build_ftsemib.py # small data build, no key needed
node video/test/run_tests.js                   # recap content tests

cd web && npm ci && npm run dev                # dashboard on live data
```

The data build overwrites the committed dataset; undo it with `git restore globe/`.

<details>
<summary><b>Deploy your own copy</b></summary>

1. Fork the repository and add these under *Settings → Secrets and variables → Actions*:
   - `FINNHUB_API_KEY` for the long-term scan and recap headlines
   - `ALPHAVANTAGE_API_KEY` for the short-term watchlist
   - `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN` for publishing
     ([how to get them](video/README.md#secrets))
2. Set *Settings → Actions → General → Workflow permissions* to *Read and write*.
3. Set *Settings → Pages* to deploy from `main`, folder `/ (root)`.
4. In `video/config.json`, change the playlist and site links to your own.

The market map needs no key. The recap skips publishing until its secrets exist.

</details>

## Limitations

- Prices are end of day, never real time.
- Index moves are the cap-weighted average of the constituents, not the official
  index level, and market caps are estimates (shares outstanding × close).
- Alpha Vantage's free tier refuses some requests. The watchlist for that day is then
  empty, and says so.
- Short interest, order flow and dark-pool data need paid sources and are not included.

## Disclaimer

For education and research only. Nothing here is financial advice.

## License

[MIT](LICENSE) © [myendmess](https://github.com/myendmess)
