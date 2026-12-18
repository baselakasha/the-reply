# Rebuild everything from scratch

How to recreate The Reply on a new machine or a new Cloudflare account. Nothing here depends on this laptop: the article database and the Cloudflare data are both rebuilt from public sources by the scripts in this repo.

```mermaid
flowchart LR
  A[1. Ingest<br/>Wikinews + Global Voices] --> B[2. Score<br/>TypeSafe Jev]
  B --> C[3. Embed<br/>Workers AI]
  C --> D[4. Export<br/>files + vectors]
  D --> E[5. Upload<br/>R2 articles]
  D --> F[6. Insert<br/>Vectorize vectors]
  E --> G[7. Deploy Worker]
  F --> G
```

All commands run from the `code/` folder, except where a step says otherwise. `.env` and `data/` live in the repo root, next to `code/`.

Steps 1 to 3 build the local Postgres database (the source of truth). Steps 4 to 6 copy what the Worker needs to Cloudflare. Step 7 is a normal push to `main`.

## 0. Set up once

1. Install Docker, [uv](https://docs.astral.sh/uv/) and Node 22.
2. In the repo root, `cp .env.example .env` and fill it in. For Cloudflare you need an API token with these permissions (Cloudflare dashboard, My Profile, API Tokens), and your account id:
   - Workers Scripts: Edit
   - Workers R2 Storage: Edit
   - Vectorize: Edit
   - Workers AI: Read
   The token also needs **Account API Tokens: Edit** for the next step only (it creates two narrower tokens). You can drop that permission afterwards.
3. Create the Cloudflare resources with OpenTofu (once per account). From the repo root:

```bash
uv run --no-project infra/bootstrap.py    # state bucket + two scoped tokens, written to .env
infra/tofu.sh apply                       # R2 articles bucket + Vectorize index
```

See [infra.md](infra.md). On an account that already has these two resources from an older setup, `tofu apply` would fail with "already exists": adopt them first with `import` blocks, as described there.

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

## 3. Embed (about 2 minutes)

```bash
uv run python -m embed.workers_ai
```

Embeds the best 12,500 light articles on Cloudflare Workers AI and stores the vectors in Postgres. It stops at the free daily limit; run it again the next day to continue.

## 4. Export

```bash
uv run python -m embed.export_articles ../data/export
```

Writes `data/export/articles/{id}.json` (12,500 files) and `data/export/vectors.ndjson` in the repo root. `data/` is git-ignored.

## 5. Upload the articles to R2 (about 1 hour)

```bash
uv run python -m embed.upload_r2 ../data/export
uv run python -m embed.upload_r2 ../data/export --missing-only --workers 4   # finish anything throttled
```

Cloudflare allows about 1,200 API calls per 5 minutes per token, so this is slow and some files get throttled. `--missing-only` lists the bucket and uploads only what is absent. Re-running is always safe.

## 6. Insert the vectors into Vectorize

Vectorize accepts 1,000 vectors at a time and throttles bulk inserts (error code 971), so send the file in chunks and wait a minute before repeating any chunk that is refused:

```bash
split -l 1000 ../data/export/vectors.ndjson ../data/export/vec_
cd worker
for f in ../../data/export/vec_*; do npx wrangler vectorize insert the-reply --file "$f" --env-file ../../.env; sleep 10; done
npx wrangler vectorize info the-reply --env-file ../../.env      # expect 12500 vectors
```

## 7. Deploy

Push to `main`. GitHub Actions first runs the unit tests (a separate stage; nothing is deployed if one fails), then builds the web app, deploys the Worker and tags the release (see `.github/workflows/deploy.yml`). The repository needs the secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` and the variable `SITE_URL`.

To deploy by hand instead:

```bash
cd web && npm ci && npm run build
cd ../worker && uv run pywrangler deploy --env-file ../../.env
```

## Check it worked

```bash
curl -s -X POST https://<your-worker>.workers.dev/api/match \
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
