"""Offline first-visit selection probabilities."""


def weights(matches, *, best_similarity=None):
    # The Worker's former first-visit defaults (the margin is now 0, see docs/benchmark.md). The best match always qualifies for the near pool.
    best = matches[0][0]
    if best_similarity is None:
        best_similarity = best
    floor = best - 0.05
    raw = [sim - floor + 0.02 if best_similarity >= 0.40 and i < 8 and sim >= floor else 0
           for i, (sim, _) in enumerate(matches)]
    return [w / (sum(raw) or 1) for w in raw]
