# MVP: random article page (local first)

**Status: built and working locally** (14 Dec 2026). The API listens on port 8010 because port 8000 was already in use on this machine.

## Context
The ingest and ranking work is done (27,756 real articles in local Postgres) but nothing displays them. This MVP is the first visible thing: open the page, get one **random article** from the database, laid out like a newspaper. No comment box, no matching, no ranking yet; those come later.

The MVP **runs locally only**. Cloudflare comes later (see "Later: Cloudflare"). Constraints: React front end with **atomic design**, **Python** back end, no LLM at runtime.

## Decisions
- **Back end: FastAPI**, reading the existing local Postgres directly with `psycopg` (already a dependency). One endpoint: `GET /api/articles/random`.
- **Keep it easy to move to Workers later:** the database query lives in one small module (`api/articles.py`) that returns plain dicts. `api/main.py` only wires HTTP to it. Moving to a Python Worker later means replacing that module's data source, not rewriting the app.
- **Front end:** Vite + React + TypeScript in `web/`, atomic design, `npm` (pnpm is not installed). In dev, Vite proxies `/api` to the API.
- **Rendering `body_html`:** it was sanitised with `nh3` at ingest, so it is injected with `dangerouslySetInnerHTML` inside one `ArticleBody` component and nowhere else.
- **Tooling:** `uv` for Python, Docker Postgres as it is now (nothing to export or upload).
- **Pool:** all 27,756 articles.

## Layout (new files)
```
api/
  __init__.py
  main.py                    FastAPI app, GET /api/articles/random, error handling
  articles.py                random_article(conn) -> dict (article plus its images)
web/                         Vite + React + TypeScript
  src/api/                   fetch client + Article types
  src/components/
    atoms/                   Button, Heading, Text, Rule, Stamp, Skeleton
    molecules/               ArticleMeta (source slug, date, "N years ago", unsigned/author),
                             PhotoFigure (img + caption + credit/licence, onError fallback),
                             Attribution (link to original, licence, repost note)
    organisms/               Masthead, ArticleBody, ArticleHeader, PhotoGallery
    templates/               NewspaperPage (masthead + column + footer slots)
  src/pages/HomePage.tsx     fetches a random article, loading / error states, "Another one" button
  src/styles/                tokens.css (newsprint cream, ink, pencil red) + global.css
```
Fonts are self-hosted through `@fontsource` packages (Fraunces for headlines, Newsreader for text), not loaded from Google. Colours follow the earlier "The Reply" design tokens (#F5F0E5, #1C1814, #B5321D); the project name stays a placeholder in the masthead.

## Steps
1. **API:** add `fastapi` and `uvicorn` to the root project (`uv add`). `random_article` picks an id with `SELECT id FROM news_articles ORDER BY random() LIMIT 1` (reads ids only, not bodies), then loads that row and its `article_images`. Response: `{id, source, url, title, author, publishedAt, categories, bodyHtml, wordCount, license, repostNote, images[{url, caption, credit, licenseNote}]}`. A database failure returns a JSON error with a 5xx, never an empty article.
2. **Front end:** build the atoms to organisms listed above, then `HomePage`. Show a skeleton while loading, an error panel with retry, and fall back to a drop-cap block when a photo fails to load (hotlinked photos break). Every article shows: source, date, link to the original, licence, repost note if present, and credit plus licence under each photo (required by CC BY and the project brief). Authors: show "Unsigned" when null.
3. **Dev wiring:** `uv run uvicorn api.main:app --reload` (port 8000) and `npm run dev` in `web/` (Vite proxy `/api` to 8000). `.gitignore` gains `node_modules/` and `web/dist/`.
4. **Docs:** short "Front end and API" section in `docs/design.md` (commands, layout); update the project memory file.

## Out of scope for this MVP
Comment box, matching, light mode, "why you got this" quips, ranking use, photo layouts that need image sizes, any Cloudflare deployment.

## Verification
- `uv run uvicorn api.main:app` then `curl localhost:8000/api/articles/random` several times: different ids, all fields present, images array matches `article_images`.
- `npm run typecheck && npm run build` in `web/` pass.
- Open the page in the browser: the article renders with columns, photos and attribution links; "Another one" loads a new article; stop the API and confirm the error state shows; block an image URL and confirm the fallback.

## Later: Cloudflare (not part of the MVP)
Decisions already researched, for when we deploy:
- **Search:** Cloudflare **Vectorize** for comment matching. Free plan holds about 13,000 vectors at 384 dimensions, so the 10,492 top-ranked articles fit free; all 27,756 need Workers Paid (about $5 a month, plus pennies). Vectorize holds only vectors and up to 10 KiB of metadata per vector, so small fields (title, source, date, `grim` flag) go in metadata.
- **Article text:** one JSON file per article in **R2** (10 GB free) is simpler than D1. D1 also works but its free plan caps writes at 100k rows a day, and the one-off import is about 95k rows unless `article_images` is `WITHOUT ROWID`.
- **Runtime model call:** embedding the reader's comment needs an embedding model (for example Workers AI, about $0.02 per million tokens). It is not a generative LLM but it is a model call, so it is a decision for that step.
- **Unverified:** whether Python Workers can use R2 and Vectorize bindings (only D1 was confirmed), and whether Python fits the free plan's 10 ms CPU limit.
