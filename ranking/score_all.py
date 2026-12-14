"""Score every article with Jev and store the raw answers in article_scores.

    uv run python -m ranking.score_all [--limit N] [--workers 8]

Resumable: articles that already have scores from this model are skipped. A failed call is reported
and skipped (never stored as an answer), so a re-run picks it up.
"""
import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

from psycopg.types.json import Jsonb

from ingest import common
from ranking import questions as q

CHUNK = 400
PRICE_PER_TOKEN = 0.042 / 1e6

PENDING = """
SELECT a.id, a.source, a.title, a.categories, left(a.body_text, 3000)
FROM news_articles a
WHERE NOT EXISTS (SELECT 1 FROM article_scores s
                  WHERE s.article_id = a.id AND s.model = %s AND s.question = 'engaging')
ORDER BY a.id
"""
INSERT = """
INSERT INTO article_scores (article_id, question, model, value, probabilities)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (article_id, question, model) DO UPDATE
  SET value = EXCLUDED.value, probabilities = EXCLUDED.probabilities, scored_at = now()
"""


def score(client, art: dict):
    """Returns (article_id, rows, input_tokens) or (article_id, None, error text)."""
    try:
        resp = client.system_one(state=q.build_state(art), questions=q.build_questions(), model=q.MODEL)
        raw = resp.model_dump()
        answers, model = raw["answers"], raw["model"]
        rows = []
        for name in q.NOULS:
            rows.append((art["id"], name, model, answers[name]["noul"], None))
        eng = answers["engaging"]
        rows.append((art["id"], "engaging", model, eng["score"], Jsonb(eng["probabilities"])))
        return art["id"], rows, raw["usage"]["input_tokens"]
    except Exception as e:  # surfaced as a failure, never as an answer
        return art["id"], None, f"{type(e).__name__}: {e}"[:200]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    key = os.environ.get("TYPESAFE_API_KEY") or os.environ.get("TYPE_SAFE_KEY")
    if not key:
        raise SystemExit("No TypeSafe key in .env (TYPE_SAFE_KEY or TYPESAFE_API_KEY). Nothing was sent.")
    from typesafe_sdk import TypeSafeClient

    with common.connect() as conn:
        with conn.cursor() as cur:
            cur.execute(PENDING, (q.MODEL,))
            keys = ["id", "source", "title", "categories", "body_text"]
            todo = [dict(zip(keys, r)) for r in cur.fetchall()]
        if args.limit:
            todo = todo[: args.limit]
        print(f"{len(todo)} articles to score with {q.MODEL}, {args.workers} at a time", flush=True)

        done = failed = tokens = 0
        errors: dict[str, int] = {}
        t0 = time.time()
        with TypeSafeClient(api_key=key) as client, ThreadPoolExecutor(args.workers) as pool:
            for start in range(0, len(todo), CHUNK):
                chunk = todo[start:start + CHUNK]
                chunk_failed = 0
                with conn.cursor() as cur:
                    for art_id, rows, info in pool.map(lambda a: score(client, a), chunk):
                        if rows is None:
                            failed += 1
                            chunk_failed += 1
                            errors[info] = errors.get(info, 0) + 1
                            continue
                        cur.executemany(INSERT, rows)
                        done += 1
                        tokens += info
                conn.commit()
                rate = done / max(time.time() - t0, 1e-9)
                eta = (len(todo) - done - failed) / rate / 60 if rate else 0
                print(f"  {done}/{len(todo)} scored, {failed} failed, {rate:.1f}/s, ~{eta:.0f} min left, "
                      f"${tokens * PRICE_PER_TOKEN:.3f} so far", flush=True)
                if chunk_failed > len(chunk) // 4:
                    print("Too many failures in one chunk, stopping. Errors seen:")
                    for e, n in errors.items():
                        print(f"  {n}x {e}")
                    raise SystemExit(1)
        print(f"finished: {done} scored, {failed} failed, {tokens:,} input tokens, "
              f"${tokens * PRICE_PER_TOKEN:.3f}, {(time.time() - t0) / 60:.1f} min")
        for e, n in errors.items():
            print(f"  {n}x {e}")


if __name__ == "__main__":
    main()
