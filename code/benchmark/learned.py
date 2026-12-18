"""Offline only. Train and evaluate a pairwise linear reranker on saved remarks."""
import hashlib
import json
import random
from pathlib import Path

from ranking.reply_model import features, score, shortlist, top_three
from .selection import weights

DATA = Path(__file__).resolve().parents[2] / "data"
BASE = DATA / "benchmark"
OUT = BASE / "learned"
SEED = 2718
METHODS = ("weighted", "first", "learned", "three")


def folds(groups):
    rng = random.Random(SEED)
    result = {}
    for group in groups.values():
        texts = list(group)
        rng.shuffle(texts)
        for i, q in enumerate(texts):
            if q in result:
                raise ValueError("Duplicate comment")
            result[q] = i % 5
    return result


def archive(comments, matches):
    import numpy as np
    original = np.load(BASE / "summaries/original.npz")
    examples = np.load(BASE / "replies/reader_comments.npz")
    queries = np.load(BASE / "remarks/queries.npz")
    if len({str(x["revision"]) for x in (original, examples, queries)}) != 1:
        raise ValueError("Inconsistent embedding revisions")
    ids = original["ids"].tolist()
    index = {aid: i for i, aid in enumerate(ids)}
    phrases = {str(r["id"]): r["comments"] for r in
               map(json.loads, (DATA / "reader_comments/comments.jsonl").read_text().splitlines())}
    if set(ids) != set(phrases):
        raise ValueError("Incomplete reader phrases")

    for cache, texts in ((queries, comments), (examples, [p for k in ids for p in phrases[k]])):
        raw = json.dumps([str(cache["model"]), str(cache["revision"]), texts]).encode()
        if hashlib.sha256(raw).hexdigest() != str(cache["digest"]):
            raise ValueError("Cached text or ordering changed since embedding")

    def norm(x):
        return x / np.linalg.norm(x, axis=1, keepdims=True)

    avg = norm(examples["vectors"].reshape(len(ids), 5, -1).mean(axis=1))
    blend = norm(.7 * avg + .3 * original["vectors"])
    centrality = blend @ blend.mean(axis=0)
    sims = dict(zip(comments, queries["vectors"] @ blend.T, strict=True))
    for q, hits in matches.items():
        if not np.allclose([sims[q][index[k]] for _, k in hits], [v for v, _ in hits], atol=1e-6):
            raise ValueError("Cached blend scores do not match vectors")
    return index, phrases, centrality, sims


def load():
    groups = json.loads(Path(__file__).with_name("remarks.json").read_text())
    assignment = folds(groups)
    matches = json.loads((BASE / "remarks/matches.json").read_text())
    rows = json.loads((BASE / "remarks/results.json").read_text())
    expected = {(q, k) for method in matches.values() for q, hits in method.items() for _, k in hits}
    if (len(rows) != len(expected) or {(r["comment"], r["id"]) for r in rows} != expected
            or set(matches["blend"]) != set(assignment)
            or any(len({k for _, k in hits}) != 50 for hits in matches["blend"].values())):
        raise ValueError("Missing or duplicate judgments or incomplete blend rankings")
    index, phrases, centrality, sims = archive(sum(groups.values(), []), matches["blend"])
    data = {q: {} for q in assignment}
    for r in rows:
        q, aid = r["comment"], r["id"]
        i = index[aid]
        x = features(q, float(sims[q][i]), r["title"], r["excerpt"], phrases[aid], float(centrality[i]))
        data[q][aid] = (x, r)
    return assignment, matches["blend"], data


def pairs(group):
    """Prefer clear successes to near misses. Equal total training weight per remark."""
    import numpy as np
    x = np.array([list(f.values()) for f, _ in group.values()], dtype=float)
    y = np.array([[r["jev"], r["deepseek"]] for _, r in group.values()])
    quality = y.mean(axis=1) + (y >= 3).sum(axis=1) + (y.min(axis=1) >= 3)
    i, j = np.where(quality[:, None] > quality[None, :] + .25)
    agree = (y[i] > y[j]).all(axis=1)
    weight = (quality[i] - quality[j]) * np.where(agree, 2., 1.)
    # Sample a fixed number per comment to bound memory for the full archive.
    if len(i) > 1024:
        keep = np.random.default_rng(SEED).choice(len(i), 1024, replace=False)
        i, j, weight = i[keep], j[keep], weight[keep]
    return x[i] - x[j], weight / weight.sum() if len(weight) else weight


def train(training, names):
    """Newton steps on L2-regularised pairwise logistic loss, with training-only scaling."""
    import numpy as np
    delta, weight = zip(*training, strict=True)
    x, w = np.concatenate(delta), np.concatenate(weight)
    if not len(w):
        raise ValueError("No informative training pairs")
    w /= w.sum()
    scale = np.maximum(np.sqrt(w @ (x*x)), 1e-6)
    x /= scale
    beta = np.zeros(x.shape[1])
    penalty = .04 * np.eye(len(beta))
    for _ in range(20):
        p = 1 / (1 + np.exp(np.clip(x @ beta, -50, 50)))
        grad = penalty @ beta - x.T @ (w*p)
        hessian = penalty + (x.T * (w*p*(1-p))) @ x
        step = np.linalg.solve(hessian, grad)
        beta -= step
        if np.linalg.norm(step) < 1e-8:
            break
    return dict(version=1, weights=dict(zip(names, (beta / scale).tolist(), strict=True)))


def evaluate(group, hits, model):
    ranked = shortlist([(k, s, score(model, group[k][0])) for s, k in hits])
    original = shortlist([(k, s, s) for s, k in hits])
    probabilities = {
        "weighted": {k: p for (_, k), p in zip(hits, weights(hits), strict=True) if p},
        "first": {r[0]: 1. for r in original[:1]},
        "learned": {r[0]: 1. for r in ranked[:1]},
        "three": top_three(ranked),
    }
    metrics = {}
    for name, probs in probabilities.items():
        def expected(fn):
            return sum(p * fn(group[k][1]) for k, p in probs.items())
        m = metrics[name] = {}
        for judge in ("jev", "deepseek"):
            m[judge] = expected(lambda r: r[judge] >= 3)
            m[judge + "_mean"] = expected(lambda r: r[judge])
        m["both"] = expected(lambda r: min(r["jev"], r["deepseek"]) >= 3)
        order = original if name in ("weighted", "first") else ranked
        m["coverage8"] = float(any(min(group[k][1]["jev"], group[k][1]["deepseek"]) >= 3
                                   for k, _, _ in order[:8]))
    candidates = {}
    for k, sim, value in ranked:
        r = group[k][1]
        candidates[k] = dict(similarity=sim, score=value, **{f: r[f] for f in
                             ("title", "url", "excerpt", "jev", "deepseek", "reason")})
    return dict(metrics=metrics, probabilities=probabilities, candidates=candidates)


def aggregate(records):
    import numpy as np
    result = {}
    for name in METHODS:
        result[name] = {key: float(np.mean([r["metrics"][name][key] for r in records]))
                        for key in records[0]["metrics"][name]}
    draws = np.random.default_rng(SEED).integers(len(records), size=(10000, len(records)))
    for name in ("weighted", "first"):
        diff = np.array([r["metrics"]["learned"]["both"] - r["metrics"][name]["both"] for r in records])
        result["vs_" + name] = dict(delta=float(diff.mean()), gains=int((diff > 1e-9).sum()),
                                    losses=int((diff < -1e-9).sum()),
                                    ci=np.percentile(diff[draws].mean(axis=1), [2.5, 97.5]).tolist())
    return result


def split(assignment, fold):
    return ([q for q in assignment if assignment[q] != fold],
            [q for q in assignment if assignment[q] == fold])


def main():
    from .learned_report import render
    assignment, matches, data = load()
    training = {q: pairs(group) for q, group in data.items()}
    names = list(next(iter(next(iter(data.values())).values()))[0])
    records = []
    for fold in range(5):
        train_q, test_q = split(assignment, fold)
        model = train([training[q] for q in train_q], names)
        for q in test_q:
            run = evaluate(data[q], matches[q], model)
            records.append(dict(comment=q, category=next(iter(data[q].values()))[1]["category"],
                                fold=fold, **run))
    metrics = aggregate(records)
    categories = {r["category"] for r in records}
    metrics["categories"] = {c: aggregate([r for r in records if r["category"] == c])
                             for c in sorted(categories)}
    metrics["passes"] = (metrics["learned"]["both"] >= .25 and
                         all(metrics["learned"]["both"] > metrics[b]["both"] and
                             all(metrics["learned"][j] >= metrics[b][j] for j in ("jev", "deepseek"))
                             for b in ("weighted", "first")))
    final = train(list(training.values()), names)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in (("metrics", metrics), ("results", records), ("model", final)):
        (OUT / f"{name}.json").write_text(json.dumps(obj, indent=2, allow_nan=False))
    (OUT / "report.html").write_text(render(records, metrics))
    print(f"{len(records)} held-out remarks · both judges must score at least 3/5")
    print(f"{'Policy':25} {'First pick':>12} {'Any in top 8':>14}")
    for name, label in (("weighted", "Weighted"), ("first", "Highest similarity"),
                        ("learned", "Learned"), ("three", "Learned top three")):
        print(f"{label:25} {metrics[name]['both']:12.1%} {metrics[name]['coverage8']:14.1%}")
    print("Learned reranker meets target" if metrics["passes"] else "Learned reranker misses target")
    print(OUT / "report.html")


if __name__ == "__main__":
    main()
