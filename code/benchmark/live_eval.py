"""Run the 120 remarks through a running Worker (wrangler dev or the live site) and save the article each one gets.

    uv run python -m benchmark.live_eval http://localhost:8799 NAME

Writes data/benchmark/live/NAME.json in the format benchmark.headline_eval reads (--matches), plus the time of every request.
Only the synthetic remarks are sent. Requests run one at a time, so the times are not inflated by queueing.
"""
import argparse
import json
import time
import urllib.request
from statistics import median

from . import grading
from .remarks import COMMENTS

OUT = grading.OUT / "live"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base")
    ap.add_argument("name")
    args = ap.parse_args()
    picks, times, errors = {}, [], []
    for text in (c for group in COMMENTS.values() for c in group):
        req = urllib.request.Request(args.base.rstrip("/") + "/api/match", data=json.dumps({"comment": text, "seen": []}).encode(),
                                     headers={"content-type": "application/json", "user-agent": "reply-benchmark/1.0"})
        t = time.perf_counter()
        aid = None
        for attempt in range(3):  # a 5xx is retried and counted, so a flaky site shows up in the numbers
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    aid = json.load(resp)["id"]
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break
                errors.append(e.code)
                time.sleep(1)
        times.append(time.perf_counter() - t)
        if aid is not None:
            picks[text] = [[1.0, str(aid)]]
    OUT.mkdir(parents=True, exist_ok=True)
    # Beside it, the cosine-only first pick for the same remarks, so headline_eval compares like with like.
    base = json.loads((grading.OUT / "pool/headline_matches.json").read_text())["0.0"]
    (OUT / f"{args.name}.json").write_text(json.dumps({"cosine only": {c: base[c][:1] for c in picks}, args.name: picks}))
    (OUT / f"{args.name}_times.json").write_text(json.dumps(times))
    times.sort()
    print(f"{len(picks)} of {len(times)} matched; per request: median {median(times):.2f}s, 90th percentile "
          f"{times[int(len(times) * .9)]:.2f}s, slowest {times[-1]:.2f}s; server errors (retried): {len(errors)} {sorted(set(errors))}")


if __name__ == "__main__":
    main()
