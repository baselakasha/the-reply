# Newspaper: Design Overview

## The idea

The reader writes a short comment **before** seeing anything. Then a real article appears, laid out like a newspaper page, chosen *because of* what they wrote. The comment isn't posted anywhere; it steers what they get.

Articles are **real, not AI-generated**. AI only helps pick them.

## Content: Wikinews + Global Voices

The first plan used Wikipedia, but encyclopedia entries don't read like news, so it was dropped and its data deleted. The content now comes from two openly licensed news sources.

| Source | Articles | Style | Licence |
|---|---|---|---|
| **Wikinews** (English) | 21,676 | Short wire-style news, 2004 to 2026 (most from 2005-2010), about 350 words | CC BY 2.5; public domain before 25 Sep 2005 |
| **Global Voices** (English) | 6,080 | Longform reporting and features from around the world, 2007 to 2026, about 880 words | CC BY 3.0 (partner reposts flagged, terms may differ) |

Total: **27,756 articles and about 33,600 photos**, about 263 MB in Postgres (with scores).

Filters decided with the user:

- **Global Voices:** English only; the Quick Reads category and the Politics, Governance, Digital Activism, Protest, Freedom of Speech, Censorship and Elections categories are excluded.
- **Wikinews:** nothing is dropped by category. Elections, Economy and business, Transport, Weather and Education were first excluded as dry, but that removed famous news (Obama's 2008 win, Trump's 2024 win, plane crashes, hurricanes), so they were re-included and the Jev ranking handles dry articles instead.
- Articles under 80 words are skipped.

Every article shown must credit its source, link to the original and name the licence.

## How it works

```mermaid
flowchart LR
    subgraph offline["Offline: ingest"]
        W["Wikinews dump<br/>+ Global Voices API"] --> I["Ingest"]
        I --> DB[("Postgres + pgvector<br/>news_articles, article_images")]
        DB --> T["Tag + embed"]
        T --> DB
    end

    subgraph online["Online: per reader"]
        R["Reader's comment"] --> M["Interpret mood + topic"]
        M --> S["Search + rank"]
        S --> F["Newspaper page"]
    end

    DB --> S
```

## Ingestion

Run every command in this document from the `code/` folder.

```
uv run python -m ingest.wikinews        # dump + API, about 15 min the first time (image lookups dominate)
uv run python -m ingest.globalvoices    # about 5 min
```

Both accept `--limit N` and `--no-db` for test runs and are safe to re-run (upsert on `(source, source_id)`). Raw downloads and API caches live in `data/` (git-ignored).

**Wikinews**
1. Download the dump (47 MB).
2. Category membership comes from the API, because Wikinews applies categories through templates.
3. Wikitext is converted locally to clean HTML; the footer (sources, sister links) is cut and the source outlets are kept in `repost_note`.
4. Photo URL, credit and licence come from the Commons API (50 files per request).

**Global Voices**
1. The server applies the category filter, so only wanted posts are downloaded (about 62 requests).
2. The series blurb ("This post is part of our Spotlight series... donate here") is removed, with the series name kept as a `Spotlight: ...` category and the author taken from the blurb when present.
3. Photo blocks become `<figure>` with caption; credit and licence wording are pulled from the caption.
4. Partner-repost attribution lines stay in the body and are copied to `repost_note`.

Rate limits respected: Wikimedia (identified client) about 150 requests a minute, one at a time; Global Voices about 2 requests a second.

## Data model

`news_articles`: `id, source, source_id, url, title, author, published_at, language, categories[], body_html, body_text, word_count, license, repost_note, fetched_at`

`article_images`: `article_id, position, url, caption, credit, license_note`

Photos are stored **by URL only** (no downloaded copies), with credit and licence beside each. Showing them can break if the source moves a file.

Known gaps: Global Voices authors are mostly missing (the API hides names and author pages are blocked), so only about 300 articles have one. Wikinews has no author (collaborative writing).

Embeddings and mood tags are added in a later step.

## Ranking: "famous or fun"

All 27,756 articles were scored once with TypeSafe's Jev (`jev-1.14.0`, about $0.91 in total across two runs). Each article gets 7 answers from its title, topics and first ~150 words: six yes/no probabilities (funny, surprising, human interest, famous figure, major event, routine report) and an "engaging" score on four levels. Raw answers sit in `article_scores`; the rank is computed from them in code, so weights can change without new API calls.

- Questions, thresholds and weights: `code/ranking/questions.py` (one file on purpose).
- Rerun or resume scoring: `uv run python -m ranking.score_all` (skips articles already scored by the same model).
- See the best and worst: `uv run python -m ranking.rank --top 25 [--source ...] [--category ...]`.
- A routine report is only penalised when it is not famous, so a famous sports result keeps its rank.

Results: 3,346 articles rank at 0.5 or higher; 947 have P(funny) above 0.7 (Wackynews averages 0.78). The top of the overall rank skews dramatic and tragic.

**Light mode.** A separate `grim` question ("Is the article a grim story about death, violence or abuse?") was asked for the 9,272 articles ranking 0.4 or higher ($0.22, 2.7 minutes). It is not part of the rank. After the Wikinews re-include it covers 10,492 articles. First-pass results on the original 9,272: 4,418 are light (P(grim) below 0.3), 1,238 unsettled, 3,616 grim (above 0.7). Use `uv run python -m ranking.rank --light` to see the light ranking. Note that "not grim" is not the same as "fun": a political trial can be light but serious, so use `funny` or `human_interest` for fun. Articles below rank 0.4 have no `grim` score and are treated as unknown.

## Matching a comment to an article

Matching is **semantic**, on the title and opening text: comments like "I'm so tired of Mondays" rarely share words with the right article.

1. Interpret the comment's mood and themes.
2. Vector-search the articles, filtered by source or category if needed.
3. Rank by one of the modes below.
4. If nothing scores well, fall back to a popular article with a witty "nothing matched" line.

| Mode | What the reader gets | How |
|---|---|---|
| **Topic** | An article about what they wrote | Nearest embeddings |
| **Mood** | An article that *feels* like their comment | Mood score combined with topic similarity |
| **Contrast** | An article that gently argues back | Close topic, opposite mood (LLM rerank of the top ~10) |
| **Surprise** | A loosely related, unexpected article | Skip the most obvious matches, pick from the middle band, favour Wackynews |

## Tagging without per-article LLM calls

| Signal | Method |
|---|---|
| Topic | Source categories, plus embeddings |
| Mood | Small pretrained emotion model on the text |
| Surprise | Wikinews "Wackynews" category, plus a retrieval trick |

The LLM is only used per reader (interpreting the comment, optional rerank, blurb), so cost scales with readers, not dataset size.

## Presentation

- Newspaper styling: masthead, serif type, columns, a "special edition" stamp.
- A printing-press reveal after the comment, which also covers processing time.
- A credit line on every article ("From Wikinews" or "From Global Voices") with a link and the licence, plus each photo's credit.

## Open decisions

- Whether to rank "famous / fun" articles with an LLM scoring pass, or rely on categories.
- Hosting (the MVP runs locally; Cloudflare plan is in `docs/mvp-plan.md`).
- Whether the reader picks a match mode or always gets the combined page.

## Front end and API (MVP, local)

The full flow from the "The Reply" design, with a **random pick instead of search**. Plan: `docs/mvp-plan.md`.

```
docker compose up --build                          # everything with hot reload: http://localhost:5173 (db, api, web)

# or outside Docker (db must be up: docker compose up -d db)
uv run uvicorn api.main:app --port 8010 --reload   # API
cd web && npm install && npm run dev               # React app, proxies /api to port 8010
cd web && npm run build                            # typecheck + production build

# unit tests (no network, no database, no secrets; CI runs the same commands before it deploys)
uv run pytest                                      # Worker picking logic, ingest, ranking, embed scripts
cd web && npm test                                 # front end (Vitest + Testing Library); npm run test:watch while editing
```

**What the tests cover.** `code/tests/` holds the Python tests. `test_worker.py` loads the real `worker/src/entry.py` with stand-ins for the Cloudflare-only modules and in-memory fakes for Workers AI, Vectorize and R2, so it tests which article a comment gets (`choose`: seen stories, the score margins, the threshold) and every API route. The ingest, ranking and embed tests use inline samples and fake HTTP and database objects. The front-end tests sit next to the code (`*.test.ts`, `*.test.tsx`). Two tests are marked `xfail` because they record known ingest bugs (Wikinews lists and bold/italics are flattened); when someone fixes one, its test starts passing and the suite fails until the marker is removed.

**The flow.** The landing page is an empty skeleton whose lines darken as the reader types (24 characters wakes it). Example chips fill the box. They are written like comments a reader would leave under an article, and each was checked against the live index to bring up related stories. Send shows "Choosing a story…" for at least 1.2 s, then the article loads with a rubber stamp with the date and "You might also wonder" (3 nearby stories). "Write another comment" starts again. The comment is sent once, in the request body, only to be embedded; it is not stored or logged, and it is echoed back in the browser. The reader's thing is always called a **comment** in the interface, never a note or message.

**Pages (all driven by one state machine, `code/web/src/hooks/useEdition.ts`):**

| View | When | Component |
|---|---|---|
| Landing + wake skeleton | before sending | `WakeSkeleton`, `CommentSection` |
| Short story | under 700 words | `StoryView` (photo, two justified columns, side rail) |
| Long read | 700 words or more | `LongformView` (photo beside headline, sticky "In this story" nav when the article has 2+ headings, rails below) |
| Nothing matched | API returns `no_match` | `FallbackView` (pigeonholes, then a well-known story). Preview: open `/?preview=nomatch` |
| Photo treatments | by lead photo size | `PhotoLayout`: none = big letter, wide, tall = beside the headline, small = taped polaroid, several = mosaic with "+N" |
| Phone | narrow screens | the same components wrap (no separate page) |

**API** (`code/api/main.py`, all take `?gentle=true`): `GET /api/articles/random`, `/api/articles/well-known` (famous_figure or major_event above 0.8), `/api/articles/{id}`. Each returns the article, its photos and a `rail` with `nearby`: the 3 articles closest in meaning (pgvector cosine distance over `article_embeddings`), shown as "You might also wonder". Picks are random only among the 12,500 embedded articles, so every article has neighbours. Gentle keeps articles with `grim` below 0.3. "The other side" was removed.

**Placeholders until comment matching exists:** the main pick is random. "Nothing matched" only appears through the preview URL or an empty gentle pool.

**Other notes**
- Atomic design in `code/web/src/components`: atoms (Button, Chip, Switch, Slug, HandNote, Heading, ArchiveStamp, SkeletonBar, TextInput), molecules (CommentForm, RailLink, PhotoFigure, Polaroid, PhotoMosaic, LetterPlate, Pigeonholes, Attribution, ...), organisms (Masthead, StoryView, LongformView, FallbackView, SideRail, ...), template `NewspaperPage`, page `HomePage`.
- Photo size is not stored in the database, so the treatment is chosen in the browser from the loaded image (`usePhotoKind`).
- Inline `<figure>` photos are stripped from the body and shown from `article_images`, so each photo carries its credit and licence. The mosaic lists credits under the grid.
- Every article links to the original and shows licence and repost note.
- Gentle switch and the dismissed "About" note are remembered in `localStorage`.
- Fonts are packaged locally (`@fontsource`): Fraunces, Newsreader, IBM Plex Mono, Reenie Beanie, UnifrakturMaguntia.
- Docker: `code/Dockerfile.api` (reads `DATABASE_URL`) and `code/web/Dockerfile` (the Vite dev server).
- Left out of the design: the "How it's made" and "GitHub" links (no destinations yet) and the project name, still the placeholder "The Reply" in `code/web/src/config.ts`.

**Gentle-only mode.** The API reads the environment variable `GENTLE_ONLY` (default `true`). When true, every pick is a light story (grim score below 0.3, 18,123 of 27,756 articles) whatever the client asks, opening a grim article by id returns 404, and the front end hides the Gentle edition switch (it asks `GET /api/config`). Set `GENTLE_ONLY=false` to show the switch and let the reader choose. With Docker: `GENTLE_ONLY=false docker compose up -d api`.
