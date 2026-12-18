"""Which cheap article features predict the main-subject label among a comment's candidates? Numpy only.

    python -m benchmark.feature_signal

Within each training comment, centre every feature and the label, then report the correlation over all pairs and
how often the best-on-this-feature candidate has a label above the comment's average.
"""
import json
import re
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
STOP = set("a an and the of to in on for with is it i my me we you your that this was be as at by or but not so just have has had are from about".split())


def words(text):
    return {w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOP and len(w) > 2}


def main():
    pairs = json.loads((OUT / "pairs.json").read_text())
    labels = json.loads((OUT / "labels.json").read_text())
    meta = {}
    for p in pairs:
        for _, i in p["hits"]:
            if i not in meta:
                for folder in ("benchmark/pool/articles", "export/articles"):
                    f = DATA / folder / f"{i}.json"
                    if f.exists():
                        a = json.loads(f.read_text())
                        meta[i] = (a["title"], a.get("wordCount") or 0, a["source"], a.get("publishedAt") or "")
                        break
    rows = []
    for p in pairs:
        got = labels.get(p["comment"], {})
        cw = words(p["comment"])
        group = []
        for rank, (cos, i) in enumerate(p["hits"]):
            if i in got and i in meta:
                t, wc, src, pub = meta[i]
                tw = words(t)
                group.append(dict(y=got[i], cos=cos, rank=-rank, overlap=len(cw & tw), jaccard=len(cw & tw) / max(1, len(cw | tw)),
                                  logwords=np.log1p(wc), short_title=-len(t), gv=src == "globalvoices",
                                  year=int(pub[:4] or 0) / 100))
        if len(group) >= 6:
            rows.append(group)
    print(len(rows), "comments")
    fit(rows)
    for name in rows[0][0]:
        if name == "y":
            continue
        xs, ys, hit = [], [], []
        for g in rows:
            x = np.array([r[name] for r in g], dtype=float)
            y = np.array([r["y"] for r in g])
            if x.std() == 0:
                continue
            xs += list(x - x.mean())
            ys += list(y - y.mean())
            hit.append(y[int(np.argmax(x))] > y.mean())
        print(f"{name:12} within-comment corr {np.corrcoef(xs, ys)[0, 1]:+.3f}   best-on-feature beats average {np.mean(hit):.1%}")


def fit(rows):
    """Least squares on within-comment centred features; 80/20 split by comment. Prints the held-out first-pick label."""
    names = ["cos", "overlap", "gv", "logwords"]
    def design(g):
        x = np.array([[r[n] for n in names] for r in g], dtype=float)
        return x - x.mean(0), np.array([r["y"] for r in g]) - np.mean([r["y"] for r in g])
    cut = int(len(rows) * 0.8)
    X = np.vstack([design(g)[0] for g in rows[:cut]])
    Y = np.concatenate([design(g)[1] for g in rows[:cut]])
    sd = X.std(0)
    w = np.linalg.lstsq(X / sd, Y, rcond=None)[0] / sd
    print("weights per unit:", dict(zip(names, np.round(w, 3))))
    held = rows[cut:]
    pick = lambda score: np.mean([g[int(np.argmax(score(g)))]["y"] for g in held])
    print(f"held-out first-pick label: model {pick(lambda g: design(g)[0] @ w):.3f}, cosine only {pick(lambda g: [r['cos'] for r in g]):.3f}, "
          f"best possible {np.mean([max(r['y'] for r in g) for g in held]):.3f}")


if __name__ == "__main__":
    main()
