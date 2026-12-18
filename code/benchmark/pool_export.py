"""Export headline plus opening for every light article, and the ids of the three candidate pools.

    uv run python -m benchmark.pool_export

Pools: current (the 12,450 in the live index), reply (the 12,500 best by reply-worthiness), all (every light article).
"""
import collections
import json

from api import articles as A
from embed.workers_ai import CHARS
from ingest import common
from ranking import questions as q

from . import grading

OUT = grading.OUT / "pool"


def main():
    with common.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT article_id, question, value FROM article_scores WHERE model=%s", (q.MODEL,))
        scores = collections.defaultdict(dict)
        for i, k, v in cur.fetchall():
            scores[i][k] = v
        cur.execute("SELECT article_id FROM article_embeddings")
        current = sorted(r[0] for r in cur.fetchall())
        light = [i for i, a in scores.items() if a.get("grim", 1) < q.NO and "everyday" in a]
        reply = sorted(sorted(light, key=lambda i: -q.reply_rank(scores[i]))[:12_500])
        fame = sorted(sorted(light, key=lambda i: -q.composite(scores[i])["rank"])[:12_500])
        cur.execute("SELECT id, title, left(body_text, %s) FROM news_articles WHERE id = ANY(%s)", (CHARS, sorted(light)))
        texts = {str(i): f"{t}\n\n{b}" for i, t, b in cur.fetchall()}
        (OUT / "articles").mkdir(parents=True, exist_ok=True)
        for i in sorted(set(light) - set(current)):  # full article JSON, so the judges see the same text as for indexed ones
            art = A.article_by_id(conn, i, gentle=False)
            art.pop("rail", None)
            (OUT / "articles" / f"{i}.json").write_text(json.dumps(art, ensure_ascii=False))
    grading.save(OUT / "articles.json", texts)
    grading.save(OUT / "pools.json", dict(current=current, fame_all=fame, reply_all=reply, all=sorted(light)))
    print(len(texts), "articles;", {n: len(v) for n, v in dict(current=current, fame_all=fame, reply_all=reply).items()})


if __name__ == "__main__":
    main()
