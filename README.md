# The Reply

A newspaper that answers you. You write a short comment first, then a **real** news or blog article appears, laid out like a newspaper page. Nothing is written by AI: the articles come from open archives, and the comment only steers the pick. Your comment is never posted or saved.

**Status:** live on Cloudflare. A comment is embedded and matched to a real article by meaning, with some variety so repeat comments don't always get the same story. Smarter matching is the next job. See `docs/` for the plan.

## Content

Real articles, kept with their photos, credits and licences, each linking back to the original:

| Source | Licence |
|---|---|
| [Wikinews](https://en.wikinews.org) (English, 2004 to 2026) | CC BY 2.5 (public domain before 25 Sep 2005) |
| [Global Voices](https://globalvoices.org) (English) | CC BY 3.0 (some partner reposts have other terms, flagged on the article) |

The article database is **not** in this repository. The ingest scripts rebuild it. A Gentle edition (on by default) hides articles about death, violence or abuse.

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node.

```bash
cp .env.example .env                       # fill in what you need
cd code
docker compose up -d db                    # Postgres + pgvector
uv run python -m ingest.wikinews           # about 15 minutes
uv run python -m ingest.globalvoices       # about 5 minutes
docker compose up --build                  # hot reload at http://localhost:5173
```

Scoring the articles (the "famous or fun" ranking and the Gentle filter) needs a TypeSafe key: see `code/ranking/` and `docs/design.md`.

Back up or restore the local database (it holds the paid-for scores):

```bash
code/scripts/db.sh backup       # writes data/backups/newspaper-<time>.dump
code/scripts/db.sh restore FILE # replaces the database, asks first
```

Production runs on Cloudflare (a Python Worker, R2 for the articles, Vectorize for the vectors). Every push to `main` deploys it and tags the release. To rebuild the data and the setup from scratch, follow [docs/rebuild-data.md](docs/rebuild-data.md).

`docker compose up` reloads the API and the site when you save. To run them outside Docker:

```bash
cd code
uv run uvicorn api.main:app --port 8010 --reload
cd web && npm install && npm run dev
```

## How it is built

All source code is in `code/`. Docs are in `docs/`.

- `ingest/` downloads and cleans articles into Postgres.
- `ranking/` scores every article once with [TypeSafe](https://typesafe.ai)'s Jev model. The ranking is computed in code from those answers.
- `api/` is a small FastAPI app.
- `web/` is React and TypeScript with atomic design.
- `docs/` holds the design, the MVP plan and the plan for moving to Cloudflare.
- Analytics is described in [docs/analytics.md](docs/analytics.md): Cloudflare Web Analytics for visits and Workers Analytics Engine for activity. Neither receives what a reader wrote. `uv run --no-project code/scripts/stats.py` opens a usage report in your browser.

## Notes

- The dev database password in `docker-compose.yml` is public and the port is bound to localhost only. Do not reuse it anywhere real.
- The code is MIT licensed (see `LICENSE`). The articles keep their own licences (CC BY, see above), and the article data is not part of this repository.

## Reply benchmark

From `code/`, run `uv run python -m benchmark.evaluate` to preview missing work or rebuild the report from cache. Add `--run` to allow potentially billable calls to Workers AI and TypeSafe Jev. The pilot embeds 20 synthetic comments and judges the ten nearest articles per comment using the local files in `data/export/`. No live reader comments are used.

Open `data/benchmark/report.html` for the results. The JSON results and individual caches live beside it. Rerun after an interruption to reuse completed work. The weighted pick simulates the Worker's default first visit using local cosine scores. Keep the benchmark weights in sync with the Worker when changing its selection logic.

For a live index comparison, run `uv run python -m benchmark.evaluate --vectorize --run` from `code/`. This queries Cloudflare's production index on each run, reuses cached embeddings and judgments, and writes a separate report under `data/benchmark/vectorize/`. The first eight hits come from the Worker's eight-result query. Two additional distinct hits from a ten-result query are for diagnosis only. Article excerpts come from the local export.

See the [pilot baseline and methodology](docs/benchmark.md).
