"""Can the judge be improved? Try other questions and other article text, and score them two ways. No paid calls without --run.

    uv run python -m benchmark.judge_variants [--run]

Two tests, each question set judged on its own and in the combinations below:
  votes:   your 24 blind votes (11 picked, 24 rejected, 11 pick-vs-other pairs): picked above rejected (AUC), pairs won.
  top 8:   the top 8 of each of the 120 remarks (960 pairs). Picking the best of 8 by each score, how often does DeepSeek (an independent
           grader, not used to choose) rate the pick 3 or above. Also the AUC against DeepSeek >= 3 over all pairs.
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from typesafe_sdk import Noul, TypeSafeClient

from ranking import questions as q
from . import atomic, grading
from .remarks import COMMENTS, RUBRIC, SYSTEM

NEW = {
    "reads_as_reply": Noul(
        instructions="Would `comment` read naturally as a reader's reply posted under `article`?",
        criteria={"true": "`comment` responds to what `article` is about, so a reader of `article` could plausibly have written it.",
                  "false": "`comment` has nothing to do with `article`, or only shares a general subject area with it."}),
    "same_situation": Noul(
        instructions="Does `article` describe the same kind of situation that `comment` describes?",
        criteria={"true": "Both are about the same specific kind of event, problem or experience.",
                  "false": "`article` is about a different event, problem or experience, even if it is nearby."}),
    "in_headline": Noul(
        instructions="Is the thing `comment` talks about named or clearly described in the headline of `article`?",
        criteria={"true": "The headline of `article` is about the same person, thing or situation as `comment`.",
                  "false": "The headline of `article` is about something else."}),
}
NEW.update({
    "fitting_reply": Noul(
        instructions="Would the writer of `comment` feel that `article` is a fitting reply to what they said?",
        criteria={"true": "The events in `article` illustrate, support, challenge or play on the point, feeling or joke in `comment`.",
                  "false": "`article` only shares a subject, a word or a general mood with `comment`, or needs an explanation to connect to it."}),
    "more_than_topic": Noul(
        instructions="Is `article` connected to `comment` by more than a shared topic?",
        criteria={"true": "Specific events or claims in `article` respond to the point the writer of `comment` makes.",
                  "false": "`article` and `comment` are only about the same subject."}),
    "shows_the_point": Noul(
        instructions="Do the events in `article` show the thing `comment` is pointing at?",
        criteria={"true": "`article` gives an example, a cause or a counterexample of what `comment` says or feels.",
                  "false": "`article` does not show what `comment` is pointing at."}),
})
QUESTIONS = {**atomic.PICK_QUESTIONS, "bears_on": atomic.QUESTIONS["bears_on"], **NEW}
# What the live site asks (lambda_app/handler.py JUDGE_QUESTIONS; a test checks the names match): the average of these answers picks the article.
LIVE_QUESTIONS = {k: QUESTIONS[k] for k in ("main_subject", "bears_on", "fitting_reply", "more_than_topic", "shows_the_point")}
SCORES = {
    "current (main_subject, same-area)": lambda a: atomic.pick_score(a),
    "main_subject alone": lambda a: a["main_subject"],
    "reads_as_reply": lambda a: a["reads_as_reply"],
    "same_situation": lambda a: a["same_situation"],
    "in_headline": lambda a: a["in_headline"],
    "main + reply mean": lambda a: (a["main_subject"] + a["reads_as_reply"]) / 2,
    "main + situation mean": lambda a: (a["main_subject"] + a["same_situation"]) / 2,
    "main + bears_on mean": lambda a: (a["main_subject"] + a["bears_on"]) / 2,
    "mean of main, reply, situation": lambda a: (a["main_subject"] + a["reads_as_reply"] + a["same_situation"]) / 3,
    "fitting_reply": lambda a: a["fitting_reply"],
    "more_than_topic": lambda a: a["more_than_topic"],
    "shows_the_point": lambda a: a["shows_the_point"],
    "mean of the three reply-feel questions": lambda a: (a["fitting_reply"] + a["more_than_topic"] + a["shows_the_point"]) / 3,
    "reply-feel three + reads_as_reply": lambda a: (a["fitting_reply"] + a["more_than_topic"] + a["shows_the_point"] + a["reads_as_reply"]) / 4,
    "main + bears_on + reply-feel three": lambda a: (a["main_subject"] + a["bears_on"] + a["fitting_reply"] + a["more_than_topic"] + a["shows_the_point"]) / 5,
    "main + reply-feel three": lambda a: (a["main_subject"] + a["fitting_reply"] + a["more_than_topic"] + a["shows_the_point"]) / 4,
    "all eight": lambda a: sum(a[k] for k in ("main_subject", "bears_on", "reads_as_reply", "same_situation", "in_headline", "fitting_reply", "more_than_topic", "shows_the_point")) / 8,
    "mean of all five": lambda a: (a["main_subject"] + a["reads_as_reply"] + a["same_situation"] + a["bears_on"] + a["in_headline"]) / 5,
}
WORDS = {"150 words (live)": 150}


def article_text(aid):
    for folder in (grading.EXPORT / "articles", grading.OUT / "pool/articles"):
        if (folder / f"{aid}.json").exists():
            art = json.loads((folder / f"{aid}.json").read_text())
            return art["title"], HTMLParser(art["bodyHtml"]).text(separator=" ", strip=True)
    raise FileNotFoundError(aid)


def state(comment, aid, words):
    title, body = article_text(aid)
    return dict(comment=comment, article=dict(title=title, opening=q.opening(body, words)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    path = lambda st: grading.cache_path("judge_variants/cache", q.MODEL, {k: v.model_dump() for k, v in QUESTIONS.items()}, st)

    # top-8 pairs of the 120 remarks, with DeepSeek's grade for each
    top = json.loads((grading.OUT / "pool/headline_matches.json").read_text())["0.0"]
    pairs = []
    for row, _, st in grading.article_jobs(top, 8, COMMENTS, RUBRIC):
        ds = json.loads(grading.cache_path("second_opinion/cache", grading.request(st, SYSTEM)).read_text())["deepseek"]
        pairs.append((row["comment"], row["id"], ds))
    # the reader's votes
    votes = json.loads(sorted((grading.OUT / "reader-review").glob("votes-*.json"))[-1].read_text())
    rows = {(r["comment"], str(r["id"])): r for r in json.loads((grading.OUT / "remarks/results.json").read_text())}
    items = []
    for v in votes["reviews"]:
        for a in v["articles"]:
            if (v["comment"], str(a)) in rows:
                lab = None if v["choice"] != "neither" and str(a) != str(v["selected"]) else int(str(a) == str(v["selected"]))
                items.append((lab, v["comment"], str(a), v["comment"] + "|" + "|".join(v["articles"])))

    jobs = {}  # (comment, id, words) -> state
    for c, i, _ in pairs:
        for w in WORDS.values():
            jobs[c, i, w] = state(c, i, w)
    for _, c, i, _ in items:
        for w in WORDS.values():
            jobs[c, i, w] = state(c, i, w)
    pending = {k: st for k, st in jobs.items() if not path(st).exists()}
    print(f"{len(jobs)} distinct requests, {len(pending)} to send, about ${len(pending) * 900 * 0.042 / 1e6:.2f}")
    if pending and not args.run:
        return
    if pending:
        with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
            def one(st):
                try:
                    resp = client.system_one(state=st, questions=QUESTIONS, model=q.MODEL)
                    grading.save(path(st), {k: resp.model_dump()["answers"][k]["noul"] for k in QUESTIONS})
                except Exception as e:
                    return type(e).__name__
            with ThreadPoolExecutor(12) as ex:
                list(ex.map(one, pending.values()))
    ans = lambda k: json.loads(path(jobs[k]).read_text())

    def auc(pos, neg):
        return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))

    for wname, w in WORDS.items():
        print(f"\n== article text: {wname}")
        print(f"{'score':34} {'votes AUC':>9} {'pairs won':>9} {'top-8 pick passes DeepSeek':>27} {'AUC vs DeepSeek':>16}")
        for name, f in SCORES.items():
            sc = {(c, i): f(ans((c, i, w))) for c, i, _ in pairs}
            vs = {(c, i): f(ans((c, i, w))) for _, c, i, _ in items}
            pos = [vs[c, i] for lab, c, i, _ in items if lab == 1]
            neg = [vs[c, i] for lab, c, i, _ in items if lab == 0]
            groups = {}
            for lab, c, i, g in items:
                groups.setdefault(g, []).append((lab, vs[c, i]))
            won = tot = 0
            for g in groups.values():
                a_ = [s for lab, s in g if lab == 1]
                b_ = [s for lab, s in g if lab is None]
                if a_ and b_:
                    tot, won = tot + 1, won + (a_[0] > b_[0])
            by_comment = {}
            for c, i, ds in pairs:
                by_comment.setdefault(c, []).append((sc[c, i], ds))
            picked = [max(v, key=lambda x: x[0])[1] for v in by_comment.values()]  # a tie keeps the first (higher cosine)
            good = [sc[c, i] for c, i, ds in pairs if ds >= 3]
            bad = [sc[c, i] for c, i, ds in pairs if ds < 3]
            print(f"{name:34} {auc(pos, neg):9.0%} {won:5}/{tot:<3} {sum(d >= 3 for d in picked) / len(picked):27.1%} {auc(good, bad):16.0%}")


if __name__ == "__main__":
    main()
