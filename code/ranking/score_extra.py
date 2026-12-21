"""Ask the extra questions (EXTRA_NOULS, e.g. 'grim') for articles that already rank well.

    uv run python -m ranking.score_extra --check          # sanity check on known titles, stores nothing
    uv run python -m ranking.score_extra --min-rank 0.4   # score and store

Resumable: articles that already have the extra answers from this model are skipped.
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor

from ingest import common
from ranking import questions as q
from ranking import rank as R

PRICE_PER_TOKEN = 0.042 / 1e6
CHUNK = 400
FETCH = "SELECT id, source, title, categories, left(body_text, 3000) FROM news_articles WHERE id = ANY(%s)"
INSERT = """
INSERT INTO article_scores (article_id, question, model, value, probabilities)
VALUES (%s, %s, %s, %s, NULL)
ON CONFLICT (article_id, question, model) DO UPDATE SET value = EXCLUDED.value, scored_at = now()
"""
# Known cases for the sanity check: grim stories, light stories and ones that are easy to confuse.
CHECK_TITLES = [
    ("grim", "At least 85 dead in shooting at Norwegian youth camp"),
    ("grim", "Austrian man kept daughter prisoner in cellar for 24 years"),
    ("grim", "Multiple explosions hit Boston Marathon"),
    ("grim", "Police in Texas arrest man eating dead girlfriend"),
    ("grim", "Virginia reporter, cameraman killed on live TV"),
    ("light", "Italian senators lobby for ice cream"),
    ("light", "'Psychic' octopus backs Spain to win World Cup"),
    ("light", "William Shatner sells kidney stone"),
    ("light", "Egyptian man names daughter 'Facebook'"),
    ("light", "Iraqi journalist throws shoes at US president George Bush"),
    ("either", "Man wakes up from coma after 19 years"),
    ("either", "Felix Baumgartner jumps from stratosphere"),
    ("either", "Trump convicted in hush money trial"),
    ("either", "Teenage girl pulled out of rubble in Haiti"),
]


def ask(client, art: dict):
    try:
        resp = client.system_one(state=q.build_state(art), questions=q.build_extra_questions(), model=q.MODEL)
        raw = resp.model_dump()
        rows = [(art["id"], name, raw["model"], raw["answers"][name]["noul"]) for name in q.EXTRA_NOULS]
        return art["id"], rows, raw["usage"]["input_tokens"], art
    except Exception as e:
        return art["id"], None, f"{type(e).__name__}: {e}"[:200], art


def fetch(ids: list[int]) -> list[dict]:
    keys = ["id", "source", "title", "categories", "body_text"]
    with common.connect() as conn, conn.cursor() as cur:
        cur.execute(FETCH, (ids,))
        return [dict(zip(keys, r)) for r in cur.fetchall()]


def client_ctx():
    key = os.environ.get("TYPESAFE_API_KEY") or os.environ.get("TYPE_SAFE_KEY")
    if not key:
        raise SystemExit("No TypeSafe key in .env. Nothing was sent.")
    from typesafe_sdk import TypeSafeClient
    return TypeSafeClient(api_key=key)


def check() -> None:
    with common.connect() as conn, conn.cursor() as cur:
        found = []
        for expect, title in CHECK_TITLES:
            cur.execute("SELECT id FROM news_articles WHERE title ILIKE %s ORDER BY id LIMIT 1", (title + "%",))
            row = cur.fetchone()
            if row:
                found.append((expect, row[0]))
    arts = {a["id"]: a for a in fetch([i for _, i in found])}
    with client_ctx() as client:
        print(f"{'expect':<7} {'P(grim)':>7}  title")
        for expect, aid in found:
            _, rows, info, art = ask(client, arts[aid])
            print(f"{expect:<7} {rows[0][3]:>7.2f}  {art['title'][:80]}" if rows else f"ERROR {info}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-rank", type=float, default=0.4)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--source", help="score every article of this source, whatever its rank")
    args = ap.parse_args()
    if args.check:
        return check()

    first = next(iter(q.EXTRA_NOULS))
    with common.connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT article_id FROM article_scores WHERE model = %s AND question = %s", (q.MODEL, first))
            have = {r[0] for r in cur.fetchall()}
        if args.source:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM news_articles WHERE source = %s ORDER BY id", (args.source,))
                ids = [i for (i,) in cur.fetchall() if i not in have]
        else:
            ids = [r["id"] for r in R.load() if r["scores"]["rank"] >= args.min_rank and r["id"] not in have]
        print(f"{len(ids)} articles still need {list(q.EXTRA_NOULS)}", flush=True)

        done = failed = tokens = 0
        errors: dict[str, int] = {}
        t0 = time.time()
        with client_ctx() as client, ThreadPoolExecutor(args.workers) as pool:
            for start in range(0, len(ids), CHUNK):
                arts = fetch(ids[start:start + CHUNK])
                chunk_failed = 0
                with conn.cursor() as cur:
                    for _id, rows, info, _art in pool.map(lambda a: ask(client, a), arts):
                        if rows is None:
                            failed += 1
                            chunk_failed += 1
                            errors[info] = errors.get(info, 0) + 1
                            continue
                        cur.executemany(INSERT, rows)
                        done += 1
                        tokens += info
                conn.commit()
                print(f"  {done}/{len(ids)} done, {failed} failed, ${tokens * PRICE_PER_TOKEN:.3f} so far", flush=True)
                if chunk_failed > len(arts) // 4:
                    print("Too many failures, stopping:", errors)
                    raise SystemExit(1)
        print(f"finished: {done} scored, {failed} failed, {tokens:,} tokens, ${tokens * PRICE_PER_TOKEN:.3f}, "
              f"{(time.time() - t0) / 60:.1f} min")
        for e, n in errors.items():
            print(f"  {n}x {e}")


if __name__ == "__main__":
    main()
