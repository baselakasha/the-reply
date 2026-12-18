"""Ask the reply-worthiness questions (REPLY_NOULS) for every light article. Dry run unless --run.

    uv run python -m ranking.score_reply                  # count and estimate the cost, send nothing
    uv run python -m ranking.score_reply --run --limit 50 # small test
    uv run python -m ranking.score_reply --run            # all light articles, resumable

Article text (public Wikinews and Global Voices) goes to TypeSafe, as in the earlier scoring runs.
"""
import argparse
import time
from concurrent.futures import ThreadPoolExecutor

from ingest import common
from ranking import questions as q
from ranking.score_extra import CHUNK, INSERT, PRICE_PER_TOKEN, client_ctx, fetch

EST_TOKENS = 450  # per article: the state plus three questions
LIGHT = "SELECT article_id FROM article_scores WHERE model=%s AND question='grim' AND value < %s"
DONE = "SELECT article_id FROM article_scores WHERE model=%s AND question=%s"


def ask(client, art):
    try:
        resp = client.system_one(state=q.build_state(art), questions=q.build_reply_questions(), model=q.MODEL)
        raw = resp.model_dump()
        rows = [(art["id"], name, raw["model"], raw["answers"][name]["noul"]) for name in q.REPLY_NOULS]
        return art["id"], rows, raw["usage"]["input_tokens"]
    except Exception as e:
        return art["id"], None, f"{type(e).__name__}: {e}"[:200]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", help="Send articles to TypeSafe (paid)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    common.load_env()
    first = next(iter(q.REPLY_NOULS))
    with common.connect() as conn:
        with conn.cursor() as cur:
            cur.execute(LIGHT, (q.MODEL, q.NO))
            light = {r[0] for r in cur.fetchall()}
            cur.execute(DONE, (q.MODEL, first))
            ids = sorted(light - {r[0] for r in cur.fetchall()})
        if args.limit:
            ids = ids[:args.limit]
        print(f"{len(ids)} light articles to score, estimated ${len(ids) * EST_TOKENS * PRICE_PER_TOKEN:.3f}")
        if not args.run or not ids:
            return
        done = failed = tokens = 0
        t0 = time.time()
        with client_ctx() as client, ThreadPoolExecutor(args.workers) as pool:
            for start in range(0, len(ids), CHUNK):
                chunk_failed = 0
                arts = fetch(ids[start:start + CHUNK])
                with conn.cursor() as cur:
                    for _id, rows, info in pool.map(lambda a: ask(client, a), arts):
                        if rows is None:
                            failed += 1
                            chunk_failed += 1
                            continue
                        cur.executemany(INSERT, rows)
                        done += 1
                        tokens += info
                conn.commit()
                print(f"  {done}/{len(ids)} done, {failed} failed, ${tokens * PRICE_PER_TOKEN:.3f} so far", flush=True)
                if chunk_failed > len(arts) // 4:
                    raise SystemExit("Too many failures, stopping.")
        print(f"finished: {done} scored, {failed} failed, ${tokens * PRICE_PER_TOKEN:.3f}, {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
