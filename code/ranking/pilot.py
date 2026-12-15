"""Small pilot: score a sample of articles with Jev and show what comes out.

    uv run python -m ranking.pilot                # dry run: prints the exact requests, sends nothing
    uv run python -m ranking.pilot --run          # sends the sample to Jev (uses TYPESAFE_API_KEY)

Raw answers are saved to data/ranking/pilot.json so any result can be re-read without new calls.
The data sent is public Wikinews / Global Voices article text (title, topics, first ~150 words).
"""
import argparse
import json
import os
import random
import statistics
from concurrent.futures import ThreadPoolExecutor

from ingest import common
from ranking import questions as q

OUT = common.ROOT / "data" / "ranking"


def sample(n: int, seed: int) -> list[dict]:
    """Random mix of both sources, plus a few Wackynews as a built-in sanity check."""
    rng = random.Random(seed)
    cols = "id, source, title, categories, body_text, word_count"
    with common.connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {cols} FROM news_articles WHERE NOT categories @> ARRAY['Wackynews']")
        pool = cur.fetchall()
        cur.execute(f"SELECT {cols} FROM news_articles WHERE categories @> ARRAY['Wackynews']")
        wacky = cur.fetchall()
    keys = cols.split(", ")
    rows = [dict(zip(keys, r)) for r in rng.sample(pool, n)] + \
           [dict(zip(keys, r)) for r in rng.sample(wacky, min(len(wacky), max(5, n // 6)))]
    return rows


def score_one(client, art: dict) -> dict:
    resp = client.system_one(state=q.build_state(art), questions=q.build_questions(), model=q.MODEL)
    answers = {k: resp.nouls[k].noul for k in q.NOULS}
    answers["engaging"] = resp.scores["engaging"].score
    raw = getattr(resp, "model_dump", lambda: None)()
    return {"id": art["id"], "title": art["title"], "source": art["source"],
            "wacky": "Wackynews" in art["categories"], "answers": answers, "raw": raw}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30, help="random articles (plus a few Wackynews)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--run", action="store_true", help="actually call the API")
    args = ap.parse_args()

    arts = sample(args.n, args.seed)
    est_tokens = sum(int(len(q.opening(a["body_text"]).split()) * 1.35) + 330 for a in arts)
    print(f"{len(arts)} articles, about {est_tokens:,} input tokens, "
          f"about ${est_tokens / 1e6 * 0.042:.4f} at $0.042 per 1M")

    if not args.run:
        print("\nDRY RUN: nothing is sent. Exact request for the first article:\n")
        print(json.dumps({"model": q.MODEL, "state": q.build_state(arts[0]),
                          "questions": {k: v.model_dump() if hasattr(v, 'model_dump') else str(v)
                                        for k, v in q.build_questions().items()}},
                         indent=2, ensure_ascii=False)[:3800])
        return

    key = os.environ.get("TYPESAFE_API_KEY") or os.environ.get("TYPE_SAFE_KEY")
    if not key:
        raise SystemExit("No TypeSafe key: set TYPESAFE_API_KEY (or TYPE_SAFE_KEY) in .env. Nothing was sent.")
    from typesafe_sdk import TypeSafeClient

    results = []
    with TypeSafeClient(api_key=key) as client, ThreadPoolExecutor(4) as pool:
        for res in pool.map(lambda a: score_one(client, a), arts):
            res["scores"] = q.composite(res["answers"])
            results.append(res)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pilot.json").write_text(json.dumps(results, indent=1, default=str))

    results.sort(key=lambda r: -r["scores"]["rank"])
    def line(r):
        a, s = r["answers"], r["scores"]
        return (f"{s['rank']:+.2f}  eng {a['engaging']:.1f}/3  funny {a['funny']:.2f}  surp {a['surprising']:.2f}  "
                f"famous {max(a['famous_figure'], a['major_event']):.2f}  routine {a['routine']:.2f}  "
                f"[{r['source'][:2]}] {r['title'][:62]}")
    print("\nTOP 12"); [print(" ", line(r)) for r in results[:12]]
    print("\nBOTTOM 6"); [print(" ", line(r)) for r in results[-6:]]
    w = [r["answers"]["funny"] for r in results if r["wacky"]]
    o = [r["answers"]["funny"] for r in results if not r["wacky"]]
    print(f"\nSanity check, mean P(funny): Wackynews {statistics.mean(w):.2f} vs the rest {statistics.mean(o):.2f}")
    print(f"unsettled (0.3-0.7) share of all noul answers: "
          f"{sum(q.NO <= r['answers'][k] <= q.YES for r in results for k in q.NOULS) / (len(results) * len(q.NOULS)):.0%}")


if __name__ == "__main__":
    main()
