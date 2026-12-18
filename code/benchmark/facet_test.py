"""Does matching what a text is doing (personal, opinion, news, funny, everyday) help pick among the top candidates? Numpy only.

    python -m benchmark.facet_test

1. A ridge classifier turns a comment embedding into facet probabilities (so no model call at request time).
2. A ridge model scores (cosine, article facets, article facet x comment facet) against the main-subject label, within each
   comment's candidates. Fitted on 80% of the training comments, tested on the other 20%.
3. Refit on all, rerank the top 8 for the 120 remarks, write data/benchmark/adapter/facet_matches.json for benchmark.headline_eval.
"""
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
FACETS = ["personal", "opinion", "news_event", "funny", "everyday"]
LAMBDA = 30.0


def ridge(X, Y, lam):
    X1 = np.hstack([X, np.ones((len(X), 1))])
    return np.linalg.solve(X1.T @ X1 + lam * np.eye(X1.shape[1]), X1.T @ Y)


def predict(W, X):
    return np.hstack([X, np.ones((len(X), 1))]) @ W


def features(cos, art, com):
    """art: (n, 5) article facets, com: (5,) comment facets -> (n, 1 + 5 + 25)."""
    inter = (art[:, :, None] * com[None, None, :]).reshape(len(art), -1)
    return np.hstack([cos[:, None], art, inter])


def main():
    facets = json.loads((OUT / "facets.json").read_text())
    pairs = json.loads((OUT / "pairs.json").read_text())
    labels = json.loads((OUT / "labels.json").read_text())
    train_q = np.load(OUT / "queries.npz")["vectors"]
    tag = lambda d: np.array([d[f] for f in FACETS])
    groups = []  # (query vector, comment text, cos, article facets, labels)
    for q, p in zip(train_q, pairs, strict=True):
        got = labels.get(p["comment"], {})
        hits = [h for h in p["hits"] if h[1] in got and h[1] in facets["articles"]]
        if len(hits) >= 6 and p["comment"] in facets["comments"]:
            groups.append((q, p["comment"], np.array([h[0] for h in hits]), np.stack([tag(facets["articles"][h[1]]) for h in hits]),
                           np.array([got[h[1]] for h in hits])))
    rng = np.random.default_rng(0)
    order = rng.permutation(len(groups))
    cut = int(len(groups) * 0.8)
    train, held = [groups[i] for i in order[:cut]], [groups[i] for i in order[cut:]]

    def comment_classifier(rows):
        X = np.stack([g[0] for g in rows])
        Y = np.stack([tag(facets["comments"][g[1]]) for g in rows])
        return ridge(X, Y, 3.0)

    cw = comment_classifier(train)
    pred = predict(cw, np.stack([g[0] for g in held]))
    truth = np.stack([tag(facets["comments"][g[1]]) for g in held])
    print("comment facet classifier, held-out correlation with Jev:",
          {f: round(float(np.corrcoef(pred[:, i], truth[:, i])[0, 1]), 2) for i, f in enumerate(FACETS)})

    def centred(rows, comment_facets):
        X, Y = [], []
        for g, com in zip(rows, comment_facets, strict=True):
            x = features(g[2], g[3], np.clip(com, 0, 1))
            X.append(x - x.mean(0))
            Y.append(g[4] - g[4].mean())
        return np.vstack(X), np.concatenate(Y)

    Xt, Yt = centred(train, predict(cw, np.stack([g[0] for g in train])))
    sd = Xt.std(0) + 1e-9
    W = np.linalg.solve((Xt / sd).T @ (Xt / sd) + LAMBDA * np.eye(Xt.shape[1]), (Xt / sd).T @ Yt) / sd
    first = lambda score: np.mean([g[4][int(np.argmax(score(g, c)))] for g, c in zip(held, pred, strict=True)])
    model = first(lambda g, c: features(g[2], g[3], np.clip(c, 0, 1)) @ W)
    print(f"held-out first-pick label: facet model {model:.3f}, cosine only {first(lambda g, c: g[2]):.3f}, "
          f"best possible {np.mean([g[4].max() for g in held]):.3f}")

    # Refit on everything and rerank the remarks' top 8.
    cw = comment_classifier(groups)
    Xa, Ya = centred(groups, predict(cw, np.stack([g[0] for g in groups])))
    sd = Xa.std(0) + 1e-9
    W = np.linalg.solve((Xa / sd).T @ (Xa / sd) + LAMBDA * np.eye(Xa.shape[1]), (Xa / sd).T @ Ya) / sd
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        rq = f["vectors"]
    base = json.loads((DATA / "benchmark/pool/headline_matches.json").read_text())["0.0"]
    comments = list(base)
    rcom = np.clip(predict(cw, rq), 0, 1)
    jev = np.stack([tag(facets["comments"][c]) for c in comments])
    print("remarks, classifier vs Jev facet correlation:",
          {f: round(float(np.corrcoef(rcom[:, i], jev[:, i])[0, 1]), 2) for i, f in enumerate(FACETS)})
    out = {"baseline": base, "facets": {}}
    for q, c in enumerate(comments):
        hits = base[c]
        art = np.stack([tag(facets["articles"][h[1]]) for h in hits])
        score = features(np.array([h[0] for h in hits]), art, rcom[q]) @ W
        out["facets"][c] = [hits[k] for k in np.argsort(-score, kind="stable")]
    changed = sum(out["facets"][c][0][1] != base[c][0][1] for c in comments)
    print("first pick changed for", changed, "of", len(comments))
    (OUT / "facet_matches.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
