"""Does judging more candidates (top 4, 8, 12, 20) give a better first article? No paid calls without --run.

    uv run python -m benchmark.depth_test (after benchmark.depth_top) [--run]

Takes the top 20 of the live index for each of the 120 remarks (local BGE vectors), scores every pair with the benchmark's pick score
(main_subject * (1 - 0.5 * same_area_only)), then for each K picks the best of the first K (a tie goes to the higher cosine).
Writes data/benchmark/pool/depth_matches.json for `benchmark.headline_eval --matches ... --depth 1` (DeepSeek grades the picks).
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

from typesafe_sdk import TypeSafeClient

from ranking import questions as q
from . import atomic, grading
from .remarks import COMMENTS, RUBRIC

OUT = grading.OUT / "pool"
KS = [1, 4, 8, 12, 20]
PRICE = 0.042 / 1e6


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--top", default="top20.json", help="file made by benchmark.depth_top")
    ap.add_argument("--out", default="depth_matches.json")
    args = ap.parse_args()
    comments = [t for g in COMMENTS.values() for t in g]
    top = json.loads((OUT / args.top).read_text())  # benchmark.depth_top
    jobs = list(grading.article_jobs(top, max(KS), COMMENTS, RUBRIC))
    path = lambda st: grading.cache_path("atomic/cache", q.MODEL, {k: v.model_dump() for k, v in atomic.PICK_QUESTIONS.items()}, st)
    pending = [st for _, _, st in jobs if not path(st).exists()]
    print(f"{len(jobs)} pairs, {len(pending)} to send, about ${len(pending) * 650 * PRICE:.2f}")
    if pending and not args.run:
        return
    if pending:
        with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
            def one(st):
                resp = client.system_one(state=st, questions=atomic.PICK_QUESTIONS, model=q.MODEL)
                grading.save(path(st), {k: resp.model_dump()["answers"][k]["noul"] for k in atomic.PICK_QUESTIONS})
            with ThreadPoolExecutor(12) as ex:
                list(ex.map(one, pending))
    score = {(row["comment"], row["id"]): atomic.pick_score(json.loads(path(st).read_text())) for row, _, st in jobs}
    out = {}
    for k in KS:
        out[f"judge top {k}"] = {}
        for c, hits in top.items():
            first = hits[:k]
            best = max(range(len(first)), key=lambda i: (score[c, first[i][1]], first[i][0]))
            out[f"judge top {k}"][c] = [[1.0, first[best][1]]]
    (OUT / args.out).write_text(json.dumps(out))
    print("saved", list(out))


if __name__ == "__main__":
    main()
