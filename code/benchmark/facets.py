"""Tag articles and comments with a few 'kind' facets (what the text is doing, not what it is about). No paid calls without --run.

    uv run python -m benchmark.facets [--run]

Articles: the 1,500 training comments' candidates and the top 8 of the 120 remarks on the live index. Comments: the
training comments and the remarks. Writes data/benchmark/adapter/facets.json {"articles": {id: {facet: p}}, "comments": {text: {facet: p}}}.
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from typesafe_sdk import Noul, TypeSafeClient

from ranking import questions as q
from . import grading

OUT = grading.OUT / "adapter"
PRICE = 0.042 / 1e6

ARTICLE = {
    "personal": Noul(
        instructions="Is `article` one person telling their own experience or story?",
        criteria={"true": "The writer describes things that happened to them, or the article follows one person's own life.",
                  "false": "The article reports events or explains a subject from the outside."}),
    "opinion": Noul(
        instructions="Is `article` mainly an opinion or argument?",
        criteria={"true": "The writer argues for a view or gives advice.",
                  "false": "The article reports facts or tells a story without arguing for a view."}),
    "news_event": Noul(
        instructions="Is `article` a news report about a public event?",
        criteria={"true": "It reports something that happened in politics, crime, disaster, business or public life.",
                  "false": "It is about private, everyday or cultural life, not a public event."}),
    "funny": Noul(
        instructions="Is `article` light-hearted or funny?",
        criteria={"true": "The tone is humorous, playful or warm.", "false": "The tone is serious, neutral or sad."}),
    "everyday": Noul(
        instructions="Is `article` about ordinary everyday life?",
        criteria={"true": "It is about home, family, pets, food, work, relationships or daily habits.",
                  "false": "It is about institutions, places, public figures or events far from daily life."}),
}
COMMENT = {
    "personal": Noul(
        instructions="Is `comment` the writer talking about their own life or experience?",
        criteria={"true": "The writer describes their own situation, habits or feelings.",
                  "false": "The writer talks about other people, events or things in general."}),
    "opinion": Noul(
        instructions="Is `comment` mainly an opinion or argument?",
        criteria={"true": "The writer states a view about how things are or should be.",
                  "false": "The writer describes a situation, feeling or joke without arguing."}),
    "news_event": Noul(
        instructions="Is `comment` a reaction to public news?",
        criteria={"true": "It responds to something happening in politics, crime, disaster, business or public life.",
                  "false": "It is about private, everyday or cultural life."}),
    "funny": Noul(
        instructions="Is `comment` a joke or light-hearted?",
        criteria={"true": "The tone is humorous or playful.", "false": "The tone is serious, neutral or sad."}),
    "everyday": Noul(
        instructions="Is `comment` about ordinary everyday life?",
        criteria={"true": "It is about home, family, pets, food, work, relationships or daily habits.",
                  "false": "It is about institutions, places, public figures or events far from daily life."}),
}


def article_state(aid):
    for folder in ("pool/articles", "../export/articles"):
        path = grading.OUT / folder / f"{aid}.json"
        if path.exists():
            art = json.loads(path.read_text())
            body = HTMLParser(art["bodyHtml"]).text(separator=" ", strip=True)
            return dict(article=dict(title=art["title"], opening=q.opening(body)))
    raise FileNotFoundError(aid)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    pairs = json.loads((OUT / "pairs.json").read_text())
    remark_hits = json.loads((grading.OUT / "pool/headline_matches.json").read_text())["0.0"]
    article_ids = sorted({h[1] for p in pairs for h in p["hits"]} | {h[1] for hits in remark_hits.values() for h in hits})
    comments = sorted({p["comment"] for p in pairs} | set(remark_hits))
    jobs = [("articles", aid, article_state(aid), ARTICLE) for aid in article_ids]
    jobs += [("comments", c, dict(comment=c), COMMENT) for c in comments]
    path = lambda kind, key, st, qs: grading.cache_path("facets/cache", q.MODEL, {k: v.model_dump() for k, v in qs.items()}, st)
    pending = [j for j in jobs if not path(*j).exists()]
    tokens = sum(len(json.dumps(j[2])) // 4 + 400 for j in pending)
    print(f"{len(article_ids)} articles, {len(comments)} comments; {len(pending)} calls to send, about ${tokens * PRICE:.2f}")
    if pending and not args.run:
        return
    if pending:
        with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
            def one(j):
                try:
                    resp = client.system_one(state=j[2], questions=j[3], model=q.MODEL)
                    grading.save(path(*j), {k: resp.model_dump()["answers"][k]["noul"] for k in j[3]})
                except Exception as e:
                    return type(e).__name__
            with ThreadPoolExecutor(12) as ex:
                for n, _ in enumerate(ex.map(one, pending), 1):
                    if n % 1000 == 0:
                        print(f"  {n}/{len(pending)}", flush=True)
    out = {"articles": {}, "comments": {}}
    for kind, key, st, qs in jobs:
        if path(kind, key, st, qs).exists():
            out[kind][key] = json.loads(path(kind, key, st, qs).read_text())
    grading.save(OUT / "facets.json", out)
    print(len(out["articles"]), "articles and", len(out["comments"]), "comments tagged")


if __name__ == "__main__":
    main()
