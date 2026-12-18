"""How long would judging the top 8 at request time take? Sends real calls (synthetic remarks, public article text only).

    uv run python -m benchmark.judge_latency [--comments 15]

For each remark: judge its 8 candidates in parallel with the main-subject question, the way a Worker would, and time the whole step.
"""
import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from statistics import median

from typesafe_sdk import TypeSafeClient

from ranking import questions as q
from . import atomic, grading
from .remarks import COMMENTS, RUBRIC


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--comments", type=int, default=15)
    args = ap.parse_args()
    base = json.loads((grading.OUT / "pool/headline_matches.json").read_text())["0.0"]
    pick = {c: base[c] for c in list(base)[::max(1, len(base) // args.comments)][:args.comments]}
    states = {row["comment"] + row["id"]: st for row, _, st in grading.article_jobs(pick, 8, {"x": list(pick)}, RUBRIC)}
    by_comment = {}
    for row, _, st in grading.article_jobs(pick, 8, {"x": list(pick)}, RUBRIC):
        by_comment.setdefault(row["comment"], []).append(st)
    times, singles = [], []
    with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
        def one(st):
            t = time.perf_counter()
            client.system_one(state=st, questions=atomic.PICK_QUESTIONS, model=q.MODEL)
            singles.append(time.perf_counter() - t)
        with ThreadPoolExecutor(8) as ex:
            for c, sts in by_comment.items():
                t = time.perf_counter()
                list(ex.map(one, sts))
                times.append(time.perf_counter() - t)
    times.sort()
    singles.sort()
    print(f"{len(times)} comments x 8 candidates in parallel: median {median(times):.2f}s, slowest {times[-1]:.2f}s, "
          f"fastest {times[0]:.2f}s")
    print(f"single call: median {median(singles):.2f}s, 90th percentile {singles[int(len(singles) * .9)]:.2f}s")


if __name__ == "__main__":
    main()
