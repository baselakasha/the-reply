"""Tune-time use of the judge: learn each article's track record offline and use it as a fixed bonus. Numpy only.

    python -m benchmark.article_prior

Per article: mean of (main-subject label minus that comment's average label) over the training comments where it was a
candidate, shrunk towards 0 by `SHRINK` pseudo-observations. Tested on held-out comments: does adding weight * prior to the cosine
pick a better first article? Also checks how many articles have any track record at all.
"""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
SHRINK = 2.0


def main():
    pairs = json.loads((OUT / "pairs.json").read_text())
    labels = json.loads((OUT / "labels.json").read_text())
    groups = []
    for p in pairs:
        got = labels.get(p["comment"], {})
        hits = [(h[0], h[1], got[h[1]]) for h in p["hits"] if h[1] in got]
        if len(hits) >= 6:
            groups.append(hits)
    order = np.random.default_rng(0).permutation(len(groups))
    cut = int(len(groups) * 0.8)
    train, held = [groups[i] for i in order[:cut]], [groups[i] for i in order[cut:]]
    total, count = defaultdict(float), defaultdict(int)
    for g in train:
        mean = np.mean([h[2] for h in g])
        for _, i, y in g:
            total[i] += y - mean
            count[i] += 1
    prior = {i: total[i] / (count[i] + SHRINK) for i in total}
    seen = np.mean([h[1] in prior for g in held for h in g])
    print(f"{len(train)} training and {len(held)} held-out comments; {seen:.0%} of held-out candidates have a track record "
          f"(median {int(np.median(list(count.values())))} comments each)")
    for w in (0, 0.5, 1, 2, 4):
        pick = np.mean([g[int(np.argmax([h[0] + w * 0.1 * prior.get(h[1], 0) for h in g]))][2] for g in held])
        print(f"prior weight {w}: held-out first-pick label {pick:.3f}")
    print(f"best possible {np.mean([max(h[2] for h in g) for g in held]):.3f}")

    # Refit on all training comments and rerank the 120 remarks' top 8 (written separately from the training comments).
    total, count = defaultdict(float), defaultdict(int)
    for g in groups:
        mean = np.mean([h[2] for h in g])
        for _, i, y in g:
            total[i] += y - mean
            count[i] += 1
    prior = {i: total[i] / (count[i] + SHRINK) for i in total}
    base = json.loads((DATA / "benchmark/pool/headline_matches.json").read_text())["0.0"]
    print(f"remarks: {np.mean([h[1] in prior for hits in base.values() for h in hits]):.0%} of top-8 candidates have a track record")
    out = {"baseline": base}
    for w in (1, 2, 4, 8):
        out[f"prior {w}"] = {c: sorted(hits, key=lambda h: -(h[0] + w * 0.1 * prior.get(h[1], 0))) for c, hits in base.items()}
        print(f"prior {w}: first pick changed for {sum(out[f'prior {w}'][c][0][1] != base[c][0][1] for c in base)} of {len(base)}")
    (OUT / "prior_matches.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
