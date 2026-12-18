"""Judge replies with several atomic yes/no questions combined in code, and check them against reader votes.

    uv run python -m benchmark.atomic            # count the calls, send nothing
    uv run python -m benchmark.atomic --run      # send the missing pairs to TypeSafe (pennies)

Each question is one judgment about the pair (comment, article headline and opening). Code combines the answers.
Answers are cached under data/benchmark/atomic/. Only the synthetic comment and public article text are sent.
"""
import argparse
import json
import os

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from typesafe_sdk import Noul, TypeSafeClient

from ranking import questions as q
from . import grading

OUT = grading.OUT / "atomic"

QUESTIONS = {
    "main_subject": Noul(
        instructions="Is the main subject of `comment` also the main subject of `article`?",
        criteria={"true": "`article` is mainly about the same person, thing or situation that `comment` talks about.",
                  "false": "`article` mentions it only in passing, or is mainly about something else."}),
    "bears_on": Noul(
        instructions="Do the events in `article` bear directly on what `comment` says?",
        criteria={"true": "`article` gives an example of, a reason for, or a counterexample to the claim, feeling "
                          "or situation in `comment`.",
                  "false": "The events in `article` are unrelated to what `comment` says, even where the subject is similar."}),
    "tone_fits": Noul(
        instructions="Would the person who wrote `comment` find the tone of `article` fitting?",
        criteria={"true": "The mood of `article` suits the mood of `comment`, for example a light story for a light remark.",
                  "false": "The mood clashes, for example a tragedy beside a joke, or a trivial story beside a serious complaint."}),
    "same_area_only": Noul(
        instructions="Do `comment` and `article` share only a general subject area?",
        criteria={"true": "Both are about the same broad area, such as housing or animals, but `article` does not "
                          "address the specific thing `comment` says.",
                  "false": "`article` addresses the specific thing `comment` says."}),
}


def combine(a):
    """Reply score from the four answers (code decides). A reply must be about the point, and not clash in tone."""
    return a["bears_on"] * (0.5 + 0.5 * a["main_subject"]) * (0.5 + 0.5 * a["tone_fits"]) * (1 - 0.5 * a["same_area_only"])


VARIANTS = {
    "subject, minus same-area": lambda a: a["main_subject"] * (1 - 0.5 * a["same_area_only"]),
    "subject + bears_on mean": lambda a: (a["main_subject"] + a["bears_on"]) / 2,
    "subject * tone": lambda a: a["main_subject"] * (0.5 + 0.5 * a["tone_fits"]),
    "mean of subject, bears_on, not same-area": lambda a: (a["main_subject"] + a["bears_on"] + 1 - a["same_area_only"]) / 3,
}


def state(r):
    return dict(comment=r["comment"], article=dict(title=r["title"], opening=r["excerpt"]))


def ask(client, st):
    path = grading.cache_path("atomic/cache", q.MODEL, {k: v.model_dump() for k, v in QUESTIONS.items()}, st)
    if path.exists():
        return json.loads(path.read_text())
    resp = client.system_one(state=st, questions=QUESTIONS, model=q.MODEL)
    answers = {k: resp.model_dump()["answers"][k]["noul"] for k in QUESTIONS}
    grading.save(path, answers)
    return answers


def auc(pos, neg):
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--rerank", action="store_true", help="re-pick the first article of each benchmark remark")
    args = ap.parse_args()
    if args.rerank:
        return rerank(args.run)
    votes = json.loads(sorted((grading.OUT / "reader-review").glob("votes-*.json"))[-1].read_text())
    rows = {(r["comment"], str(r["id"])): r for r in json.loads((grading.OUT / "remarks/results.json").read_text())}
    items = []  # (label, row): 1 picked, 0 rejected (neither), None = the other article of a pair where one was picked
    for v in votes["reviews"]:
        for a in v["articles"]:
            r = rows.get((v["comment"], str(a)))
            if r:
                items.append((None if v["choice"] != "neither" and str(a) != str(v["selected"]) else int(str(a) == str(v["selected"])), r, v))
    cat = {}
    pool = grading.OUT / "pool/articles"
    for aid in (107576, 104721):
        art = json.loads((pool / f"{aid}.json").read_text())
        body = HTMLParser(art["bodyHtml"]).text(separator=" ", strip=True)
        cat[aid] = dict(comment="My cat has a better social life than me", title=art["title"], excerpt=q.opening(body))
    states = [state(r) for _, r, _ in items] + [state(r) for r in cat.values()]
    pending = [s for s in states if not grading.cache_path("atomic/cache", q.MODEL, {k: v.model_dump() for k, v in QUESTIONS.items()}, s).exists()]
    print(len(states), "pairs,", len(pending), "to send")
    if not args.run and pending:
        return
    key = os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]
    with TypeSafeClient(api_key=key) as client:
        scored = [(lab, r, v, ask(client, state(r))) for lab, r, v in items]
        cat_scores = {aid: ask(client, state(r)) for aid, r in cat.items()}
    pos = [x for x in scored if x[0] == 1]
    neg = [x for x in scored if x[0] == 0]
    pairs = {}
    for lab, r, v, a in scored:
        pairs.setdefault(v["comment"] + "|" + "|".join(v["articles"]), []).append((lab, r, a))
    print(f"{len(pos)} picked, {len(neg)} rejected\n")
    print("Picked ranked above rejected (chance 50%), and pick-vs-other pairs won (chance 50%)")

    def report(name, f):
        a = auc([f(x[3], x[1]) for x in pos], [f(x[3], x[1]) for x in neg])
        wins = tot = 0
        for rows_ in pairs.values():
            win = [f(a_, r_) for lab, r_, a_ in rows_ if lab == 1]
            lose = [f(a_, r_) for lab, r_, a_ in rows_ if lab is None]
            if win and lose:
                tot += 1
                wins += win[0] > lose[0]
        print(f"  {name:22} {a:.0%}   {wins}/{tot} pairs")

    report("Jev reply score", lambda a, r: r["jev"])
    report("DeepSeek", lambda a, r: r["deepseek"])
    for k in QUESTIONS:
        report(k, lambda a, r, k=k: a[k])
    report("combined (in code)", lambda a, r: combine(a))
    for name, f in VARIANTS.items():
        report(name, lambda a, r, f=f: f(a))
    print("\nCat comment")
    for aid, a in cat_scores.items():
        print(f"  {cat[aid]['title'][:50]:50} combined {combine(a):.2f}  " + "  ".join(f"{k} {a[k]:.2f}" for k in QUESTIONS))



# --- rerank the top eight of every remark ------------------------------------------------------------------------

PICK_QUESTIONS = {k: QUESTIONS[k] for k in ("main_subject", "same_area_only")}


def pick_score(a):
    return a["main_subject"] * (1 - 0.5 * a["same_area_only"])


def rerank(run, depth=8, pool="fame_all"):
    from .remarks import COMMENTS, RUBRIC

    matches = json.loads((grading.OUT / "pool/matches.json").read_text())[pool]
    graded = json.loads((grading.OUT / "pool/eval.json").read_text())[pool]
    top = {c: h[:depth] for c, h in matches.items()}
    jobs = [(row, state_) for row, _, state_ in grading.article_jobs(top, depth, COMMENTS, RUBRIC)]
    key = lambda st: grading.cache_path("atomic/cache", q.MODEL, {k: v.model_dump() for k, v in PICK_QUESTIONS.items()}, st)
    pending = [st for _, st in jobs if not key(st).exists()]
    print(len(jobs), "pairs,", len(pending), "to send")
    if pending and not run:
        return
    from concurrent.futures import ThreadPoolExecutor

    def one(st):
        if key(st).exists():
            return json.loads(key(st).read_text())
        resp = client.system_one(state=st, questions=PICK_QUESTIONS, model=q.MODEL)
        out = {k: resp.model_dump()["answers"][k]["noul"] for k in PICK_QUESTIONS}
        grading.save(key(st), out)
        return out

    with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
        with ThreadPoolExecutor(8) as ex:
            answers = list(ex.map(one, [st for _, st in jobs]))
    by_comment = {}
    for (row, _), a in zip(jobs, answers, strict=True):
        by_comment.setdefault(row["comment"], []).append((row["id"], pick_score(a), a))
    grades = {c: {r["id"]: r for r in rows} for c, rows in graded.items()}
    stats = {"first by similarity": [], "main-subject pick": []}
    changed = []
    for c, items in by_comment.items():
        first = items[0][0]
        best = max(items, key=lambda x: x[1])[0]  # ties keep the earlier (more similar) article
        for name, aid in (("first by similarity", first), ("main-subject pick", best)):
            g = grades[c][aid]
            stats[name].append((g["deepseek"], g["score"]))
        if best != first:
            changed.append((c, grades[c][first]["title"], grades[c][best]["title"]))
    n = len(by_comment)
    print(f"\n{'pick':22} {'DeepSeek>=3':>12} {'Jev>=3':>8} {'both>=3':>8}")
    for name, v in stats.items():
        print(f"{name:22} {sum(d >= 3 for d, _ in v) / n:12.1%} {sum(j >= 3 for _, j in v) / n:8.1%} "
              f"{sum(d >= 3 and j >= 3 for d, j in v) / n:8.1%}")
    print(f"\nchanged the first article for {len(changed)} of {n} remarks. Examples:")
    for c, a, b in changed[:12]:
        print(f"  {c[:60]}\n     was: {a[:70]}\n     now: {b[:70]}")

if __name__ == "__main__":
    main()
