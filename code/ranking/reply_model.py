"""Small, offline-trained reply scorer. Inference uses only the standard library."""
import math
import re

STOP = set("""a an the i me my mine you your we our us they them their it its he she his her
is was are were am be been being has had have do does did of to for from on at with in by
and or if but that this those these what when how why where who which as so than too
more some about can could would should just get got like really all there here up out
one im ive id thats its dont didnt cant s t m re d ve""".split())
TONE = [set(s.split()) for s in (
    "no never not nothing nobody without don't didn't can't won't isn't doesn't",
    "annoying hate sick tired worse awful worst wrong lost bad mess angry",
    "love good better best proud happy great glad nice lovely",
    "only always every everyone everybody never nobody all nothing",
    "i my me i'm i've i'd myself we our us",
)]


def words(text):
    return re.findall(r"[\w]+(?:'[\w]+)?", (text or "").lower().replace("’", "'"))


def content(tokens):
    return [w.removesuffix("s") if len(w) > 4 and not w.endswith("ss") else w
            for w in tokens if w not in STOP and len(w) > 2]


def features(comment, similarity, title="", excerpt="", phrases=(), centrality=0.0):
    """Centrality is the article vector's mean cosine to the whole archive."""
    tokens = words(comment)
    terms = content(tokens)
    keys = set(terms)
    pairs = set(zip(terms, terms[1:]))
    denom = max(1, len(keys))

    def overlap(seq):
        hits = keys.intersection(seq)
        return (len(hits) / denom, len(pairs.intersection(zip(seq, seq[1:]))) / denom,
                sum(len(w) >= 6 for w in hits) / denom)

    headline, opening = content(words(title)), content(words(excerpt))
    examples = [words(p) for p in phrases or () if p]
    shared = [overlap(content(p)) for p in examples]
    tone = [group for group in TONE if group.intersection(tokens)]
    tone_matches = [sum(bool(g.intersection(p)) for g in tone) for p in examples]
    f = dict(similarity=similarity, centrality=centrality,
             specific_similarity=similarity * min(len(keys), 6) / 6,
             headline_length=len(headline), opening_length=len(opening),
             distinct_opening=len(set(opening)) / max(1, len(opening)),
             repetition=sum(w in keys for w in opening) / denom,
             named_words=sum(w.istitle() for w in (excerpt or "").split()) / max(1, len(words(excerpt))),
             tone=max(tone_matches, default=0), tone_mean=sum(tone_matches) / max(1, len(examples)),
             example_mean=sum(s[0] for s in shared) / max(1, len(shared)))
    for field, values in (("title", overlap(headline)), ("opening", overlap(opening)),
                          ("example", [max((s[i] for s in shared), default=0) for i in range(3)])):
        for suffix, value in zip(("words", "pairs", "long"), values, strict=True):
            f[field + "_" + suffix] = value
    return f


def score(model, values):
    return math.fsum(w * values[name] for name, w in model["weights"].items())


def shortlist(candidates, seen=()):
    """Candidates are (article id, blended cosine, reranker score) in retrieval order."""
    if not candidates or candidates[0][1] < .40:
        return []
    pool = [r for r in candidates[:50] if r[1] >= candidates[0][1] - .15]
    seen_ids = {str(i) for i in seen}
    unseen = [r for r in pool if str(r[0]) not in seen_ids]
    if seen and not unseen:
        unseen = [r for r in pool if str(r[0]) != str(seen[-1])]
    return sorted(unseen or pool, key=lambda r: -r[2])


def top_three(ranked):
    weights = [math.exp(r[2] - ranked[0][2]) for r in ranked[:3]]
    return {r[0]: w / sum(weights) for r, w in zip(ranked[:3], weights, strict=True)}
