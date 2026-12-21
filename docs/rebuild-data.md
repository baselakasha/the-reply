# Rebuild everything from scratch

How to recreate The Reply on a new machine or a new AWS account. Nothing here depends on this laptop: the article database is rebuilt from public sources by the scripts in this repo, and AWS gets a copy of it.

All commands run from the `code/` folder, except where a step says otherwise. `.env` and `data/` live in the repo root, next to `code/`.

Steps 1 and 2 build the local Postgres database (the source of truth). Step 3 puts it on AWS.

## 0. Set up once

1. Install Docker, [uv](https://docs.astral.sh/uv/), Node 22 and the AWS CLI.
2. In the repo root, `cp .env.example .env` and fill it in.

## 1. Ingest (about 20 minutes)

```bash
docker compose up -d db
uv run python -m ingest.wikinews
uv run python -m ingest.globalvoices
```

## 2. Score (needs `TYPE_SAFE_KEY`, about $1)

```bash
uv run python -m ranking.score_all
uv run python -m ranking.score_extra --min-rank 0.4    # the "grim" answer for the Gentle edition
```

Both are resumable. Skip this step by restoring a backup instead: `scripts/db.sh restore FILE` (from `code/`).

## 3. Put it on AWS

Follow "Building from nothing" in [infra-aws.md](infra-aws.md): embed the best 12,500 light articles with Titan on Bedrock (about $0.10, about 20 minutes), export them to `data/export/`, build the Lambda zip, apply OpenTofu, and upload the articles and the web build. The live site serves 7,314 articles from Wikinews, Global Voices and The Conversation (21 Dec 2026).

## Check it worked

```bash
curl -s -X POST https://<your-site>/api/match \
  -H 'content-type: application/json' \
  -d '{"comment":"This is why we need to protect the bees. No bees, no food.","seen":[]}' | head -c 200
```

You should get a bee story back.

## Optional DeepSeek summaries for search experiments

After exporting articles, run `uv run python -m ranking.summarize` from
`code/` for an offline coverage check. To generate only the missing summaries,
set `OPENROUTER_API_KEY` in the root `.env` and add `--run`. This sends each
missing public title and article text to DeepSeek via OpenRouter and incurs
token charges. The default is 32 concurrent requests. Use `--workers 8` for
a smaller run queue. A file lock prevents overlapping runs on this machine.

Each successful summary is saved immediately in `data/summaries/cache/`.
The cache key includes the article URL, title and extracted text, with a
separate namespace for each prompt and model version. The ten pilot results
are imported when the input and prompt version match. Interrupted runs can
be resumed with the same command. Only completed responses can be reused.

A complete run produces `data/summaries/deepseek.jsonl`, one record per
exported article with its ID, source, title, original URL, summary, model,
input hash, prompt version and usage. Treat generated text as unverified
search metadata. The public site still serves the original article.
The script also creates and verifies a gzip backup in `data/backups/`.
Both the cache and backup are local and ignored by Git. PostgreSQL dumps
do not include them.

To move the summaries to a new machine, copy the gzip backup along with the
exported articles. Restore matching entries offline, keeping the original
backup filename so its checksum can be verified.

```bash
uv run python -m ranking.summarize --restore ../data/backups/deepseek-<digest>.jsonl.gz
```

An existing `deepseek.jsonl` also restores missing cache entries automatically.

Run `uv run python -m ranking.summary_view` after export to create a searchable
local copy at `data/summaries/index.html`. All filtering happens in the browser.
