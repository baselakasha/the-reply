"""Grade the top picks of each headline/content blend and compare them. No paid calls without --run.

    uv run python -m benchmark.headline_eval [--run] [--depth 3]

Judges: the main-subject question (benchmark.atomic), DeepSeek with the reply rubric, and Jev's old reply score when
it is already cached. The first pick is what readers see; the average over the first `depth` is less noisy.
"""
import argparse
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from typesafe_sdk import TypeSafeClient

from ranking import questions as q
from . import atomic, grading
from .remarks import COMMENTS, RUBRIC, SYSTEM

OUT = grading.OUT / "pool"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--matches", default="headline_matches.json", help="file under data/benchmark/pool/ or a path")
    args = ap.parse_args()
    matches = json.loads((OUT / args.matches if "/" not in args.matches else Path(args.matches)).read_text())
    unique, per = {}, {}
    for w, hits in matches.items():
        top = {c: h[:args.depth] for c, h in hits.items()}
        per[w] = {}
        # Only the remarks every variant has an answer for (a live run leaves out those the site answers with "no match").
        shared = {cat: [t for t in texts if all(t in other for other in matches.values())] for cat, texts in COMMENTS.items()}
        for row, path, state in grading.article_jobs(top, args.depth, shared, RUBRIC):
            per[w].setdefault(row["comment"], []).append(row)
            unique.setdefault((row["comment"], row["id"]), (row, path, state))
    states = {k: st for k, (_, _, st) in unique.items()}
    subject_path = lambda st: grading.cache_path("atomic/cache", q.MODEL, {k: v.model_dump() for k, v in atomic.PICK_QUESTIONS.items()}, st)
    ds_path = lambda st: grading.cache_path("second_opinion/cache", grading.request(st, SYSTEM))
    need_subject = [st for st in states.values() if not subject_path(st).exists()]
    need_ds = [(ds_path(st), st) for st in states.values() if not ds_path(st).exists()]
    print(len(unique), "distinct pairs;", len(need_subject), "main-subject calls,", len(need_ds), "DeepSeek calls")
    if (need_subject or need_ds) and not args.run:
        return
    if need_ds:
        grading.judge(need_ds, 24, SYSTEM)
    if need_subject:
        with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
            def one(st):
                resp = client.system_one(state=st, questions=atomic.PICK_QUESTIONS, model=q.MODEL)
                grading.save(subject_path(st), {k: resp.model_dump()["answers"][k]["noul"] for k in atomic.PICK_QUESTIONS})
            with ThreadPoolExecutor(8) as ex:
                list(ex.map(one, need_subject))
    score = {}
    for key, st in states.items():
        sub = atomic.pick_score(json.loads(subject_path(st).read_text()))
        score[key] = dict(subject=sub, deepseek=json.loads(ds_path(st).read_text())["deepseek"])
    print(f"\n{'headline weight':>15} {'subject (1st)':>14} {'subject>=.5 (1st)':>18} {'DeepSeek>=3 (1st)':>18} "
          f"{'subject (top' + str(args.depth) + ')':>14} {'DeepSeek>=3 (top' + str(args.depth) + ')':>20}")
    for w, groups in per.items():
        first = [score[c, g[0]["id"]] for c, g in groups.items()]
        allp = [score[c, r["id"]] for c, g in groups.items() for r in g]
        print(f"{w:>15} {mean(x['subject'] for x in first):14.2f} {mean(x['subject'] >= .5 for x in first):18.1%} "
              f"{mean(x['deepseek'] >= 3 for x in first):18.1%} {mean(x['subject'] for x in allp):14.2f} "
              f"{mean(x['deepseek'] >= 3 for x in allp):20.1%}")
    print("\nCat comment, first pick by weight:")
    cat = "My cat has a better social life than me"
    for w, groups in per.items():
        print(f"  {w:>12}  {groups[cat][0]['title'][:70]}")
    print("\nHow many first picks changed from weight 0:")
    base = {c: g[0]["id"] for c, g in per[next(iter(per))].items()}
    for w, groups in per.items():
        print(f"  {w:>12}  {sum(g[0]['id'] != base[c] for c, g in groups.items())} of {len(groups)}")


if __name__ == "__main__":
    main()
