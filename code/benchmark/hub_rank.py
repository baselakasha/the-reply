"""Does the nearest article for a comment depend on the article being a 'hub'? Offline, numpy only.

    python -m benchmark.hub_rank

Some articles sit near everything (long, generic, or on common feelings) and come up for many different comments. For each
live article, hub = mean of its k highest similarities to a sample of reader-like comments. Ranking by
cosine - weight * hub (CSLS) pushes those articles down. Prints how concentrated first picks are, and writes
data/benchmark/adapter/hub_matches.json for benchmark.headline_eval.
"""
import json
from collections import Counter
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
TOP = 8
K = 10
WEIGHTS = [0.0, 0.25, 0.5, 0.75, 1.0]


def main():
    with np.load(DATA / "benchmark/pool/vectors.npz") as f:
        ids, content = f["ids"].tolist(), f["content"]
    live = json.loads((DATA / "benchmark/pool/pools.json").read_text())["fame_all"]
    pos = {int(i): n for n, i in enumerate(ids)}
    A = content[np.array([pos[int(i)] for i in live])]
    sample = np.load(OUT / "queries.npz")["vectors"]
    hub = np.sort(sample @ A.T, axis=0)[-K:].mean(axis=0)
    print(f"hub score: mean {hub.mean():.3f}, sd {hub.std():.3f}, max {hub.max():.3f}")
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        queries = f["vectors"]
    comments = [t for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for t in g]
    sims = queries @ A.T
    out = {}
    for w in WEIGHTS:
        adj = sims - w * hub
        out[f"hub {w}"] = {c: [[float(adj[q, k]), str(live[k])] for k in np.argsort(-adj[q], kind="stable")[:TOP]]
                           for q, c in enumerate(comments)}
        firsts = Counter(h[0][1] for h in out[f"hub {w}"].values())
        print(f"weight {w}: {len(firsts)} distinct first picks of {len(comments)}, most repeated {firsts.most_common(1)[0][1]}x")
    (OUT / "hub_matches.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
