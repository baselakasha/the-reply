"""Train an article-side adapter on judge labels and rank the live index for the 120 remarks with it. Torch environment.

    python -m benchmark.adapter_train

An article vector a becomes normalize((I + W) a), computed once offline, so Vectorize and the Worker are unchanged.
W starts at zero and is held near zero by weight decay. Training pairs rank the candidates of each training comment by
their main-subject score (pairwise), with a few random articles as clear negatives. A fifth of the comments are held
out to choose the strength of the decay. Writes data/benchmark/adapter/matches.json and W.npy for each decay.
"""
import json
from pathlib import Path

import numpy as np
import torch

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
DECAYS = [0.0, 0.01, 0.1, 1.0]  # relative strength of the pull back to the original vectors
TOP = 8
TEMP = 25.0
RANDOM_NEGATIVES = 4


def main():
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    with np.load(DATA / "benchmark/pool/vectors.npz") as f:
        ids, content = f["ids"].tolist(), f["content"]
    pos = {i: n for n, i in enumerate(ids)}
    live = json.loads((DATA / "benchmark/pool/pools.json").read_text())["fame_all"]
    live_rows = np.array([pos[str(i)] if str(i) in pos else pos[i] for i in live])
    pairs = json.loads((OUT / "pairs.json").read_text())
    labels = json.loads((OUT / "labels.json").read_text())
    queries = np.load(OUT / "queries.npz")["vectors"]
    items = []  # (query vector, candidate rows, labels)
    for q, p in zip(queries, pairs, strict=True):
        got = labels.get(p["comment"], {})
        cands = [(pos[h[1]], got[h[1]]) for h in p["hits"] if h[1] in got]
        if len(cands) >= 4:
            items.append((q, np.array([c[0] for c in cands]), np.array([c[1] for c in cands], dtype=np.float32)))
    order = rng.permutation(len(items))
    cut = int(len(items) * 0.8)
    train = [items[i] for i in order[:cut]]
    held = [items[i] for i in order[cut:]]
    print(len(train), "training and", len(held), "held-out comments")
    A = torch.tensor(content)

    def batch(group):
        q = torch.tensor(np.stack([g[0] for g in group]))
        k = max(len(g[1]) for g in group)
        rows = torch.zeros(len(group), k, dtype=torch.long)
        y = torch.full((len(group), k), -1.0)
        for n, g in enumerate(group):
            rows[n, :len(g[1])] = torch.tensor(g[1])
            y[n, :len(g[1])] = torch.tensor(g[2])
        return q, rows, y

    def score(W, q, rows):
        a = A[rows] + A[rows] @ W.T
        a = torch.nn.functional.normalize(a, dim=-1)
        return (q[:, None, :] * a).sum(-1)

    def pick_quality(W, group):
        q, rows, y = batch(group)
        with torch.no_grad():
            s = score(W, q, rows).masked_fill(y < 0, -9)
        best = s.argmax(1)
        return y.gather(1, best[:, None]).mean().item()

    def baseline(group):
        q, rows, y = batch(group)
        s = (q[:, None, :] * A[rows]).sum(-1).masked_fill(y < 0, -9)
        return y.gather(1, s.argmax(1)[:, None]).mean().item()

    print(f"held-out main-subject score of the first pick: baseline {baseline(held):.3f}, best possible "
          f"{np.mean([g[2].max() for g in held]):.3f}")
    qt, rt, yt = batch(train)
    results = {}
    for decay in DECAYS:
        W = torch.zeros(384, 384, requires_grad=True)
        opt = torch.optim.Adam([W], lr=2e-3)
        best_q, best_W = -1, W.detach().clone()
        for epoch in range(150):
            s = score(W, qt, rt)
            d_s = s[:, :, None] - s[:, None, :]
            d_y = yt[:, :, None] - yt[:, None, :]
            valid = (yt[:, :, None] >= 0) & (yt[:, None, :] >= 0) & (d_y > 0.1)
            loss = (torch.nn.functional.softplus(-TEMP * d_s) * d_y * valid).sum() / valid.sum().clamp(min=1)
            n = qt.shape[0]
            neg = torch.randint(0, len(live_rows), (n, RANDOM_NEGATIVES))
            neg_s = (qt[:, None, :] * torch.nn.functional.normalize(A[torch.tensor(live_rows)[neg]] + A[torch.tensor(live_rows)[neg]] @ W.T, dim=-1)).sum(-1)
            good = s.masked_fill(yt < 0, -9).max(1).values
            loss = loss + 0.3 * torch.nn.functional.softplus(-TEMP * (good[:, None] - neg_s)).mean()
            loss = loss + decay * 0.05 * (W ** 2).sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
            if epoch % 10 == 9:
                quality = pick_quality(W.detach(), held)
                if quality > best_q:
                    best_q, best_W = quality, W.detach().clone()
        print(f"decay {decay}: best held-out first-pick score {best_q:.3f}")
        results[decay] = (best_q, best_W)
    matches = {}
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        remark_queries = torch.tensor(f["vectors"])
    comments = [t for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for t in g]
    for decay, (_, W) in results.items():
        a = torch.nn.functional.normalize(A[torch.tensor(live_rows)] + A[torch.tensor(live_rows)] @ W.T, dim=-1)
        sims = (remark_queries @ a.T).numpy()
        matches[f"adapter {decay}"] = {c: [[float(sims[q, k]), str(live[k])] for k in np.argsort(-sims[q], kind="stable")[:TOP]]
                                      for q, c in enumerate(comments)}
        np.save(OUT / f"W_{decay}.npy", W.numpy())
    base = (remark_queries @ A[torch.tensor(live_rows)].T).numpy()
    matches = {"baseline": {c: [[float(base[q, k]), str(live[k])] for k in np.argsort(-base[q], kind="stable")[:TOP]]
                           for q, c in enumerate(comments)}, **matches}
    (OUT / "matches.json").write_text(json.dumps(matches))
    print("saved", list(matches))


if __name__ == "__main__":
    main()
