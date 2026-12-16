# Analytics

Two things, both on Cloudflare and both free. Neither sets a cookie, so there is no consent banner. **Neither ever receives
what a reader wrote.**

## Visits: Cloudflare Web Analytics

Page views, visitors, countries, referrers and page speed for `thereply.news`. The page loads Cloudflare's small beacon
script, added by hand in `code/web/index.html` (automatic injection did not work for pages a Worker serves from its cached
static assets, so the site is registered with `auto_install` off). The beacon token in that tag is public by design. The
beacon only counts visits to `thereply.news`, not the workers.dev address, and it never sees a comment: the comment goes
only to `/api/match`.

Set up once, with the root `.env` token (it needs the Account Analytics edit permission): register the site, then copy its
token into the tag in `index.html`.

```bash
ZONE=$(curl -s "https://api.cloudflare.com/client/v4/zones?name=thereply.news" -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" | jq -r '.result[0].id')
curl -s -X POST "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/rum/site_info" \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" -H "content-type: application/json" \
  --data "{\"zone_tag\":\"$ZONE\",\"auto_install\":false}"    # the answer contains site_token
```

Or in the dashboard: Analytics & Logs, Web Analytics, add the site, choose the manual snippet. Read the numbers there.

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

With the root `.env` token (it can read Analytics Engine), from the repo root:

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
