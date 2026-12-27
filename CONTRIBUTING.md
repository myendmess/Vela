# Contributing to Vela

Issues and pull requests are welcome. This is a solo-maintained project, so reviews may
take a few days.

## Principles

1. **Free tier only.** No paid data provider or hosting.
2. **A missing number beats a wrong one.** Skip what is unavailable, and never replace
   good data with bad. Problems that need attention should fail the run, which opens an issue.
3. **No secrets in code.** Keys live in GitHub Actions secrets, or in a local `.env`
   that Git ignores (see [`.env.example`](.env.example)).
4. **One provider per scanner.** Finnhub serves the long-term scan and recap news, Alpha
   Vantage the short-term watchlist. This keeps each within its request quota.

## Where things live

| Area | Stack | Docs |
|---|---|---|
| Dataset builders, `globe/scripts/` | Python 3.11 | [`globe/README.md`](globe/README.md) |
| Frontend, `web/` | Svelte 5, Tailwind, Vite | [`globe/README.md`](globe/README.md#change-the-frontend) |
| Daily recap, `video/` | Node.js without npm packages, ffmpeg | [`video/README.md`](video/README.md) |
| Report scanners, `scripts/` | Python 3.11 | Notes at the top of each file |

## Checks

CI runs these on every pull request:

```bash
pip install -r requirements-dev.txt
ruff check .
pytest

node video/test/run_tests.js
node video/test/run_render_tests.js   # needs ffmpeg and Montserrat

cd web && npm ci && npm run build
```

- **Frontend changes:** commit the rebuilt files under `globe/` too.
- **Recap changes:** preview with `node video/make_video.js --render-only recap.mp4`.
- **Workflow changes:** run the workflow from your branch in the Actions tab. For the
  recap, use `dry_run` or `render_only` so nothing is published.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/), for example
`fix(globe): …`, `feat(video): …` or `docs: …`.

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
