"""Top 20 of the live index for each remark, local BGE vectors. Numpy only: `uv run --offline --no-project --python 3.12 --with numpy python -m benchmark.depth_top`."""
import argparse
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/pool"


def main():
    ap = argparse.ArgumentParser()
    ap.parse_args()
    with np.load(OUT / "vectors.npz") as f:
        ids, content = f["ids"].tolist(), f["content"]
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        queries = f["vectors"]
    comments = [t for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for t in g]
    live = json.loads((OUT / "pools.json").read_text())["fame_all"]
    pos = {int(i): n for n, i in enumerate(ids)}
    A = content[np.array([pos[int(i)] for i in live])]
    sims = queries @ A.T
    top = {c: [[float(sims[q, k]), str(live[k])] for k in np.argsort(-sims[q], kind="stable")[:20]] for q, c in enumerate(comments)}
    (OUT / "top20.json").write_text(json.dumps(top))
    print("saved", len(top))


if __name__ == "__main__":
    main()
