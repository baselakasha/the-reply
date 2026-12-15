# Plan: moving the newspaper to Cloudflare (free plan first)

Status: **plan only, nothing built or deployed.** The local app (React + FastAPI + Docker Postgres) works today; see `docs/design.md` and `docs/mvp-plan.md`. Figures below come from Cloudflare's pricing and docs pages read on 14 Dec 2026 and from our own estimates; recheck them before relying on them.

## Goal
Run the whole app on Cloudflare's free plan: one Worker serving the React build and a Python API that matches a reader's comment to a real article. No generative LLM at runtime, and the comment is never stored.

## Decisions made
| Topic | Decision |
|---|---|
| Hosting | One **Worker with static assets** (not Pages). The React build is served as static files; only `/api/*` runs Python. |
| Article text | One JSON file per article in **R2** (about 120 MB for all 27,756). |
| Search | **Vectorize** index, `bge-small-en-v1.5`, 384 dimensions. |
| How many vectors | **12,500** best-ranked light (not grim) articles. 13,000 x 384 = 4.99M dimensions, too close to the free 5M cap. |
| Embedding the articles | **Done on Workers AI** (14 Dec 2026): 12,500 vectors in the local table `article_embeddings` (`embed/workers_ai.py`, `cls` pooling, unit length). The run took under two minutes and never hit the daily limit. Not yet uploaded to Vectorize. |
| Embedding the comment | Workers AI, same model, at request time, with `pooling: "cls"` (the default is `mean`, which is incompatible). An embedding model, not a generative LLM. |
| Gentle-only | Already built: env var `GENTLE_ONLY` (default true). On Cloudflare it becomes a Worker variable. |
| Infrastructure as code | **OpenTofu** for the R2 bucket and Vectorize index, in this repo's own `infra/` with its own state. **Wrangler** deploys the Worker code and bindings. |
| Local development | `docker compose` for the app as it is now. Later `pywrangler dev` running the same Worker code. R2 is simulated locally. **Vectorize and Workers AI use the real production index** (option A, chosen): no separate dev index and no local fake. Local runs only query the index; uploads and deletes happen only in the explicit upload step. |
| Backups | `scripts/db.sh backup` writes a compressed dump to `data/backups/` (git-ignored, keeps the last 10). `restore FILE` replaces the database after a confirmation. Postgres stays the source of truth. |
| Removed feature | The "Why you got this" note is no longer part of the product. |
| Repo | Will be public (see Safety). |

## Architecture
```
Browser (React) ---> Worker (Python)
                       |-- /api/*  --> embed comment (Workers AI) --> Vectorize --> article ids
                       |                                  ids --> R2 (article JSON)
                       '-- everything else: static React build
```
Offline, on your machine: ingest -> Jev scoring (existing) -> choose 12,500 -> embed on Workers AI (done) -> upload vectors to Vectorize and article JSON to R2.

## Free-plan fit
| Limit | Our use | Fits? |
|---|---|---|
| Vectorize stored dimensions, 5M | 12,500 x 384 = 4.8M | Yes, with a small margin |
| Vectorize queried dimensions, 30M a month | About 4.8M + 384 per query, so roughly 65,000 queries a month | Yes for a demo |
| R2 storage 10 GB, 1M writes, 10M reads | About 120 MB, 28k writes | Yes |
| Workers AI, 10,000 neurons a day | About 0.04 neurons per comment | Yes |
| Workers requests, 100,000 a day | API calls only (static files are free) | Yes |
| Worker CPU, 10 ms per request | Real Worker measured: `/api/match` median 8 ms, p90 9 ms, max 11 ms | Fits, with little headroom |

The Worker, R2, Vectorize and Workers AI limits are **account-wide**, so they are shared with everything else on the account (including any other buckets and Workers in it).

## Steps
1. **Safety first (before the first git commit).** Scan the tree for secrets, extend `.gitignore` (`.terraform/`, `*.tfstate*`, `.wrangler/`, `*.tfvars`), and keep only `.env.example` with placeholders. The folder is not a git repo yet, so there is no history to clean.
2. **Verify the open questions** (below), mainly Python Worker bindings and the OpenTofu provider.
3. **Embedding job: done.** `embed/workers_ai.py` embedded the 12,500 best-ranked light articles (grim below 0.3) on Workers AI, so articles and comments use the same model and `cls` pooling. No local embedding.
4. **Export.** Write article JSON files plus a small manifest, and the vectors with their metadata (title, source, year) ready for upload.
5. **Infra with OpenTofu** in `infra/`: R2 bucket and Vectorize index (384 dimensions, cosine). Own state key, scoped API token, no secrets in code. Never declare anything another state already manages.
6. **Worker** (`worker/`, Python): `GET /api/match` takes the comment, embeds it, queries Vectorize (filtering on the light flag), reads articles from R2, returns the article and its 3 nearest articles for "You might also wonder" (a second Vectorize query using the matched article's own vector, excluding itself). Keep `random`, `well-known` and by-id endpoints. `wrangler.jsonc` has the assets, bindings and `GENTLE_ONLY`.
7. **Front end:** replace the random pick with the match call; the comment is sent only to the Worker for embedding and is not logged or stored. Real "no match" when the top score is below a threshold.
8. **Reproducibility:** a Makefile (`make embed`, `make upload`, `make infra`, `make deploy`), `.env.example`, pinned dependencies (`uv.lock`, `package-lock.json`), and `staging` and `production` environments in `wrangler.jsonc`.
9. **Deploy** after explicit approval. Creating the real resources and deploying are outward-facing, so each needs a yes first.

## Open questions: answers so far (research, 14 Dec 2026)
| Question | Answer |
|---|---|
| Account plan? | **Free** (user confirmed). All free limits above apply. |
| Can we create a new bucket? Do limits overlap? | A **new R2 bucket** in the same account is fine and free. But the free allowances are **account-wide**: 10 GB R2 storage, 1M writes, Workers requests, Vectorize dimensions and Workers AI neurons are shared with everything else in the account, whatever bucket holds the files. The newspaper needs about 120 MB of R2. Use a separate API token limited to the new bucket. |
| Python Worker bindings (R2, Vectorize, AI)? | **Confirmed (14 Dec 2026).** A throwaway test Worker (since deleted) used all three from Python: embed with `cls` pooling (384 dims, unit length), query Vectorize, read the article from R2. Notes: `pywrangler dev --remote` is unsupported, so use `remote: true` per binding; binding results may already be Python dicts, so convert only if `to_py` exists. |
| Python Worker CPU on free (10 ms per invocation)? | **Measured on the real deployed Worker (15 Dec 2026), free plan.** 40 `POST /api/match` requests read from `wrangler tail`: min 6 ms, median 8, p90 9, max 11; 2 of 40 over 10 ms. `/api/articles/random`: 4 to 5 ms. Every outcome was `ok`. The earlier test Worker (before the splice-instead-of-parse change) measured median 9, p90 15, max 21. It fits, but with little headroom: a longer article or a slow start could cross 10 ms. If errors appear, Workers Paid (about $5 a month) is the fix. Worker startup time was about 460 ms. |
| Match cutoff? | **Vectorize scores are not plain cosine.** The same vector scored about 0.15 lower in Vectorize than in pgvector, with the same neighbours. Calibrated on Vectorize scores: real comments 0.38 to 0.63, nonsense 0.35 to 0.48, so the ranges overlap. `MATCH_THRESHOLD` is 0.40, which mainly rejects gibberish and one-word comments. |
| OpenTofu provider supports Vectorize? | **Not confirmed.** The v5 provider is generated from Cloudflare's API schemas, and the Vectorize API has an index create call, so a `cloudflare_vectorize_index` resource is likely. Check the registry docs, or create the index with Wrangler instead. |
## Costs
- One-off: embedding the 12,500 articles on Workers AI stayed inside the free daily allowance.
- Monthly on the free plan: $0. If a paid plan is needed (CPU limit, or to search all 18,123 light or 27,756 articles): about $5 a month plus pennies.
- Searching all 27,756 on the free plan would need vectors of about 128 dimensions (for example `embeddinggemma-2`, unverified); the light pool of 18,123 would fit at 256 dimensions. Not planned now.

## Safety (public repo)
- Commit: `.tf` files, `wrangler.jsonc`, scripts, Dockerfiles, `.env.example`, docs.
- Never commit: `.env`, `*.tfvars` with real values, any `*.tfstate*`, `.terraform/`, `backend.hcl` with keys, `.wrangler/`, `data/`, `logs/`.
- Do not hard-code the Cloudflare account ID or state endpoint; read them from variables or the environment.
- The Wikimedia contact in `.env` is approved only for Wikimedia requests; keep it out of docs and scripts.

## Not in scope here
The remaining ingest of recent news. (The "why you got this" note and "The other side" story were removed from the product.)
