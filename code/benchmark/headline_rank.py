"""Rank the live index for every remark with a headline/content blend. Offline, numpy only.

    python -m benchmark.headline_rank        (the numpy environment, see docs/benchmark.md)

The stored vector for an article would be normalize(w * headline + (1 - w) * content), so production keeps one vector
per article. w = 0 is today's index. Writes data/benchmark/pool/headline_matches.json.
"""
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/pool"
WEIGHTS = [0.0, 0.15, 0.3, 0.5, 0.65, 0.8, 1.0]
TOP = 8


def main():
    with np.load(OUT / "vectors.npz") as f:
        ids, content, headline = f["ids"].tolist(), f["content"], f["headline"]
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        queries = f["vectors"]
    comments = [t for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for t in g]
    live = json.loads((OUT / "pools.json").read_text())["fame_all"]
    pos = {int(i): n for n, i in enumerate(ids)}
    rows = np.array([pos[i] for i in live])
    result = {}
    for w in WEIGHTS:
        blend = w * headline[rows] + (1 - w) * content[rows]
        blend /= np.linalg.norm(blend, axis=1, keepdims=True)
        sims = queries @ blend.T
        result[str(w)] = {c: [[float(sims[q, k]), str(live[k])] for k in np.argsort(-sims[q], kind="stable")[:TOP]]
                          for q, c in enumerate(comments)}
    (OUT / "headline_matches.json").write_text(json.dumps(result))
    print("saved", list(result))


if __name__ == "__main__":
    main()
