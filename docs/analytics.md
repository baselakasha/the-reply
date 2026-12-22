# Analytics

> Since 21 December 2026 the site runs on AWS. Activity is one JSON line per event in CloudWatch Logs (`record()` in
> `code/lambda_app/handler.py`); the Workers Analytics Engine sections below describe the old setup, and `scripts/stats.py`
> reads only that old data.

Neither visit counting nor activity logging sets a cookie, so there is no consent banner. **Neither ever receives what a
reader wrote.**

## Visits: Matomo

Visits to `thereply.news` are counted by a self-hosted Matomo (site 5), loaded by `code/web/src/lib/analytics.ts` with
cookies turned off. Nothing is loaded on localhost. Besides page views, Matomo counts clicks on links to other sites, and
two events: `Comment / Sent` (never the words) and `Page / Opened How I made this`.

## Activity: Workers Analytics Engine

The Worker (`record()` in `worker/src/entry.py`) writes one small data point per event to the dataset `the_reply`
(binding `ANALYTICS` in `worker/wrangler.jsonc`). The dataset is created by the first write.

| Column | Meaning |
|---|---|
| `index1` / `blob1` | event: `match`, `article` or `error` |
| `blob2` | outcome. `match`: `matched`, `no_match`, `bad_request`. `article`: `ok`, `not_found`. `error`: `server_error` |
| `blob3` | detail. `article`: how it was reached (`match`, `id`, `random`, `well-known`). `error`: the error type |
| `blob4` | article id (empty if none) |
| `double1` | best match score (`-1` if not applicable) |
| `double2` | candidates the pick was made from (`-1` if not applicable) |
| `double3` | how many stories the reader had already seen (`-1` if not applicable) |

Only fixed words, numbers and article ids are recorded. The comment, its length and anything made from its words are not.
`tests/test_worker.py` checks this. Writing data can never fail a request.

### Reading it

The quick way is the report script. It builds a page and opens it in your browser:

```bash
uv run --no-project code/scripts/stats.py              # last 7 days: writes data/stats/report.html and opens it
uv run --no-project code/scripts/stats.py --days 30    # a longer window
uv run --no-project code/scripts/stats.py --no-open    # write the page but do not open it
uv run --no-project code/scripts/stats.py --text       # the same summary in the terminal
uv run --no-project code/scripts/stats.py --raw        # the latest 30 data points as they were written
```

The page shows five headline numbers (comments sent, share that found a story, average best score, stories served,
problems), a stacked chart of comments per day (matched, no match, rejected, with each day's total printed and a hover
tooltip), the same numbers as a table, the most served stories with titles, how readers reached a story, and any errors.
It follows your light or dark setting.

- **Reads only.** It uses the root `.env` token (Account Analytics Read) and never prints it.
- **Private and offline.** The page is one file with no scripts or fonts from the internet, so opening it sends nothing
  anywhere. It lives in `data/stats/`, which is git-ignored.
- **Titles.** The dataset holds article ids only. Titles come from `data/export/articles/` (made by
  `embed.export_articles`). Without that folder you still get the ids.
- **Counts** use `SUM(_sample_interval)`, so they stay right if Cloudflare ever samples a busy dataset.
- **Days are UTC**, and a quiet day shows as an empty slot, not a gap in the axis.
- **Weak matches.** The page counts matches scoring under 0.45, as a hint of how close the 0.40 no-match cut-off is
  (`WEAK_SCORE` in the script).

For anything else, query the SQL API directly:

```bash
set -a; . ./.env; set +a
sql() { curl -s -X POST "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/analytics_engine/sql" \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" --data "$1"; }

# the latest events (timestamp has to be in the SELECT list to ORDER BY it)
sql "SELECT timestamp, blob1 AS event, blob2 AS outcome, blob3 AS detail, blob4 AS article, double1 AS best
     FROM the_reply ORDER BY timestamp DESC LIMIT 20"

# comments sent per day, and how many found a story
sql "SELECT toDate(timestamp) AS day, blob2 AS outcome, SUM(_sample_interval) AS n
     FROM the_reply WHERE blob1 = 'match' GROUP BY day, outcome ORDER BY day DESC, outcome"

# the most served stories this week
sql "SELECT blob4 AS article, SUM(_sample_interval) AS views FROM the_reply
     WHERE blob1 = 'article' AND blob2 = 'ok' AND timestamp > NOW() - INTERVAL '7' DAY
     GROUP BY article ORDER BY views DESC LIMIT 20"

# how good are the matches? (average best score of comments that matched)
sql "SELECT AVG(double1) AS avg_best_score FROM the_reply WHERE blob1 = 'match' AND blob2 = 'matched'"
```

Use `SUM(_sample_interval)`, not `COUNT()`: Analytics Engine may sample busy datasets. Data is kept for 3 months.
