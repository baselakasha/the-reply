"""Match a remark to the nearest judged comment and serve the article the judge liked best for it. Numpy only.

    python -m benchmark.comment_lookup

For each of the 120 remarks: find the closest training comments (comment to comment), take each one's best-graded
article (main-subject score), and fill up to eight with today's ranking. Writes data/benchmark/adapter/lookup_matches.json.
"""
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
TOP = 8
MIN_SCORE = 0.3  # only trust a judged article that the judge actually liked


def main():
    pairs = json.loads((OUT / "pairs.json").read_text())
    labels = json.loads((OUT / "labels.json").read_text())
    train_q = np.load(OUT / "queries.npz")["vectors"]
    best = []  # (article id, score) of the judge's favourite for each training comment
    for p in pairs:
        got = labels.get(p["comment"], {})
        best.append(max(got.items(), key=lambda kv: kv[1]) if got else (None, 0))
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        queries = f["vectors"]
    comments = [t for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for t in g]
    base = json.loads((DATA / "benchmark/pool/headline_matches.json").read_text())["0.0"]
    sims = queries @ train_q.T
    out = {}
    for name, k in (("lookup k=1", 1), ("lookup k=3", 3), ("lookup k=10", 10)):
        out[name] = {}
        for q, c in enumerate(comments):
            picks, seen = [], set()
            for n in np.argsort(-sims[q], kind="stable")[:k * 3]:
                aid, score = best[n]
                if aid and score >= MIN_SCORE and aid not in seen:
                    seen.add(aid)
                    picks.append([float(sims[q, n]), aid])
                if len(picks) == k:
                    break
            out[name][c] = (picks + [h for h in base[c] if h[1] not in seen])[:TOP]
    out = {"baseline": base, **out}
    (OUT / "lookup_matches.json").write_text(json.dumps(out))
    print("saved", list(out))


if __name__ == "__main__":
    main()
