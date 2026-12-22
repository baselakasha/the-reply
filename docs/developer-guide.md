# Developer guide

How to run, deploy and find your way around [The Reply](../README.md). Commands start from the repository root.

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

The Conversation comes from its Atom feeds: run `python3 scripts/fetch_conversation.py`, then in `code/` run `ingest.conversation`, `ranking.score_extra --source theconversation` and `embed.bedrock --source theconversation` with `uv run python -m`.

Scoring the articles (the "famous or fun" ranking and the grim filter) needs a TypeSafe key: see `code/ranking/` and [design.md](design.md).

Back up or restore the local database (it holds the paid-for scores):

```bash
code/scripts/db.sh backup       # writes data/backups/newspaper-<time>.dump
code/scripts/db.sh restore FILE # replaces the database, asks first
```

`docker compose up` reloads the API and the site when you save. To run them outside Docker:

```bash
cd code
uv run uvicorn api.main:app --port 8010 --reload
cd web && npm install && npm run dev
```

The dev database password in `docker-compose.yml` is public and the port is bound to localhost only. Do not reuse it anywhere real.

## Deploy

Pushing to `main` tests and deploys the site with GitHub Actions. See [infra-aws.md](infra-aws.md) for the AWS setup and [rebuild-data.md](rebuild-data.md) to rebuild the data and the setup from scratch.

## Code layout

All source code is in `code/`. Docs are in `docs/`.

- `ingest/` downloads and cleans articles into Postgres.
- `ranking/` scores every article once with [TypeSafe](https://typesafe.ai)'s Jev model. The ranking is computed in code from those answers.
- `api/` is a small FastAPI app.
- `web/` is React and TypeScript with atomic design.
- `lambda_app/` is the API that runs on AWS; `infra-aws/` (repo root) declares the AWS resources.

The text of "How I made this" is in `code/web/src/content/howIMadeThisPaper.md`.

## Reply benchmark

From `code/`, compare four ranking policies on 120 synthetic remarks using the saved local grades and vectors. The command runs offline and prints the share of first picks accepted by both judges.

```bash
uv run --offline --no-project --python 3.12 --with numpy python -m benchmark
```

See [setup, results and blind reader review](benchmark.md).
