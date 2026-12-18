"""Grade the adapter's training pairs with the main-subject questions (benchmark.atomic). No paid calls without --run.

    uv run python -m benchmark.adapter_judge [--run]

Writes data/benchmark/adapter/labels.json: {comment: {article id: main-subject score}}.
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

from typesafe_sdk import TypeSafeClient

from ranking import questions as q
from . import atomic, grading
from .remarks import RUBRIC

OUT = grading.OUT / "adapter"
PRICE = 0.042 / 1e6
TOKENS = 650  # per pair with two questions, from the earlier runs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    pairs = json.loads((OUT / "pairs.json").read_text())
    matches = {p["comment"]: p["hits"] for p in pairs}
    depth = len(pairs[0]["hits"])
    jobs = [(row, st) for row, _, st in grading.article_jobs(matches, depth, {"train": list(matches)}, RUBRIC)]
    path = lambda st: grading.cache_path("atomic/cache", q.MODEL, {k: v.model_dump() for k, v in atomic.PICK_QUESTIONS.items()}, st)
    pending = [st for _, st in jobs if not path(st).exists()]
    print(f"{len(jobs)} pairs, {len(pending)} to send, estimated ${len(pending) * TOKENS * PRICE:.2f}")
    if pending and not args.run:
        return
    if pending:
        with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
            def one(st):
                try:
                    resp = client.system_one(state=st, questions=atomic.PICK_QUESTIONS, model=q.MODEL)
                    grading.save(path(st), {k: resp.model_dump()["answers"][k]["noul"] for k in atomic.PICK_QUESTIONS})
                except Exception as e:  # a failed call is skipped and picked up by the next run
                    return type(e).__name__
            with ThreadPoolExecutor(12) as ex:
                for n, err in enumerate(ex.map(one, pending), 1):
                    if n % 1000 == 0:
                        print(f"  {n}/{len(pending)}", flush=True)
    labels = {}
    for row, st in jobs:
        if path(st).exists():
            labels.setdefault(row["comment"], {})[row["id"]] = atomic.pick_score(json.loads(path(st).read_text()))
    grading.save(OUT / "labels.json", labels)
    print(sum(len(v) for v in labels.values()), "labelled pairs for", len(labels), "comments")


if __name__ == "__main__":
    main()
