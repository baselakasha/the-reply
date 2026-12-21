# The Reply

A newspaper that answers you. You write a short comment first, then a **real** news or blog article appears, laid out like a newspaper page. Nothing is written by AI: the articles come from open archives, and the comment only steers the pick. Your comment is never posted or saved.

**Status:** live on AWS, behind Cloudflare. A comment is embedded and matched to a real article by meaning, with some variety so repeat comments don't always get the same story. Smarter matching is the next job. See `docs/` for the plan.

## Content

Real articles, kept with their photos, credits and licences, each linking back to the original:

| Source | Licence |
|---|---|
| [Wikinews](https://en.wikinews.org) (English, 2004 to 2026) | CC BY 2.5 (public domain before 25 Sep 2005) |
| [Global Voices](https://globalvoices.org) (English) | CC BY 3.0 (some partner reposts have other terms, flagged on the article) |
| [The Conversation](https://theconversation.com) | CC BY-ND 4.0: text unaltered, with their page view counter. Only photos whose own credit is CC BY, CC BY-SA, CC0 or public domain are shown |

The Conversation comes from its Atom feeds: `python3 scripts/fetch_conversation.py`, then `uv run python -m ingest.conversation`, `ranking.score_extra --source theconversation` and `embed.bedrock --source theconversation` in `code/`.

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

Production runs on AWS (CloudFront, S3, a Python Lambda and Titan embeddings on Bedrock), with Cloudflare in front for DNS and bot protection. Deploys are manual for now: see [docs/infra-aws.md](docs/infra-aws.md). To rebuild the data and the setup from scratch, follow [docs/rebuild-data.md](docs/rebuild-data.md).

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
- `lambda_app/` is the API that runs on AWS; `infra-aws/` (repo root) declares the AWS resources.
- `docs/` holds the design, the MVP plan and the earlier Cloudflare plan.
- Analytics: Cloudflare Web Analytics for visits, and one log line per event in CloudWatch for activity. Neither receives what a reader wrote.

## Notes

- The dev database password in `docker-compose.yml` is public and the port is bound to localhost only. Do not reuse it anywhere real.
- The code is MIT licensed (see `LICENSE`). The articles keep their own licences (CC BY, see above), and the article data is not part of this repository.

## Reply benchmark

From `code/`, compare four ranking policies on 120 synthetic remarks using the
saved local grades and vectors. The command runs offline and prints the share
of first picks accepted by both judges.

```bash
uv run --offline --no-project --python 3.12 --with numpy python -m benchmark
```

See [setup, results and blind reader review](docs/benchmark.md).
