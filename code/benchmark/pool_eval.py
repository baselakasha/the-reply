"""Grade the top eight of each candidate pool with both judges (cached grades are reused) and compare the pools.
No paid calls without --run.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from . import grading
from .remarks import COMMENTS, RUBRIC, SYSTEM

OUT = grading.OUT / "pool"
DEPTH = 8


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    matches = json.loads((OUT / "matches.json").read_text())
    unique, rows = {}, {}
    for name, hits in matches.items():
        rows[name] = {}
        top = {c: h[:DEPTH] for c, h in hits.items()}
        for row, path, state in grading.article_jobs(top, DEPTH, COMMENTS, RUBRIC):
            rows[name].setdefault(row["comment"], []).append(row)
            unique.setdefault((row["comment"], row["id"]), (row, path, state))
    ds = {k: (grading.cache_path("second_opinion/cache", grading.request(st, SYSTEM)), st) for k, (_, _, st) in unique.items()}
    pending = [(p, st) for p, st in ds.values() if not p.exists()]
    print(len(unique), "distinct pairs,", len(pending), "new DeepSeek grades", flush=True)
    if args.run and pending:
        grading.common.load_env()
    with ThreadPoolExecutor(2) as pool:
        if args.run and pending:
            fut = pool.submit(grading.judge, pending, 48, SYSTEM)
        ready = grading.score_jobs(list(unique.values()), args.run, RUBRIC, 12)
        if not args.run and (not ready or pending):
            return
        if pending:
            fut.result()
    for k, (row, _, _) in unique.items():
        row["deepseek"] = json.loads(ds[k][0].read_text())["deepseek"]
    for groups in rows.values():
        for c, hits in groups.items():
            for r in hits:
                r.update(score=unique[c, r["id"]][0]["score"], deepseek=unique[c, r["id"]][0]["deepseek"])
    print(f"{'pool':8} {'first both':>10} {'first jev':>9} {'first ds':>8} {'both@8':>7} {'jev@8':>6} {'ds@8':>5} {'share both (all 8)':>18}")
    for name, groups in rows.items():
        g = list(groups.values())
        ok = lambda r: r["score"] >= 3 and r["deepseek"] >= 3
        print(f"{name:8} {mean(ok(x[0]) for x in g):10.1%} {mean(x[0]['score'] >= 3 for x in g):9.1%} "
              f"{mean(x[0]['deepseek'] >= 3 for x in g):8.1%} {mean(any(ok(r) for r in x) for x in g):7.1%} "
              f"{mean(any(r['score'] >= 3 for r in x) for x in g):6.1%} {mean(any(r['deepseek'] >= 3 for r in x) for x in g):5.1%} "
              f"{mean(ok(r) for x in g for r in x):18.1%}")
    grading.save(OUT / "eval.json", {n: {c: [{k: r[k] for k in ('id', 'title', 'similarity', 'score', 'deepseek')} for r in v]
                                         for c, v in g.items()} for n, g in rows.items()})


if __name__ == "__main__":
    main()
