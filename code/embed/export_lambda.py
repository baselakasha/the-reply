"""Export the Titan-embedded articles for the AWS Lambda: the vector files it ships with and the article JSON for S3.

    uv run python -m embed.export_lambda OUT_DIR [--count N]

Writes OUT_DIR/vectors.npy (float32, one row per article), OUT_DIR/ids.json and OUT_DIR/meta.json (title, source, year
and the opening the judge reads, in the same row order), plus OUT_DIR/articles/{id}.json (the exact text served from
S3). scripts/build_lambda.sh packs the first three into the Lambda zip; scripts/upload_articles.sh sends the articles.
Reads the local database only; nothing is uploaded here. --count limits the export to the first N articles, for a test.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from api import articles as A
from embed.bedrock import DIMENSIONS, MODEL
from embed.workers_ai import LIGHT, pick_ids
from ingest import common
from ranking import questions


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--count", type=int, default=None, help="export only the first N articles (default: all)")
    args = ap.parse_args()
    (args.out / "articles").mkdir(parents=True, exist_ok=True)
    common.load_env()
    with common.connect() as conn, conn.cursor() as cur:
        chosen = set(pick_ids())  # embeddings of articles that dropped out of the top list stay local, not in the index
        # The Conversation's articles are not ranked, only checked for grim subjects: every light one goes in.
        cur.execute(
            "SELECT a.id FROM news_articles a JOIN article_scores s ON s.article_id = a.id "
            "WHERE a.source = 'theconversation' AND s.question = 'grim' AND s.model = %s AND s.value < %s",
            (questions.MODEL, LIGHT),
        )
        chosen |= {i for (i,) in cur.fetchall()}
        cur.execute("SELECT article_id, embedding::text FROM article_embeddings_titan WHERE model=%s ORDER BY article_id", (MODEL,))
        rows = [(i, v) for i, v in cur.fetchall() if i in chosen][: args.count]
        ids, vectors, metas = [], [], []
        for i, vec_text in rows:
            art = A.article_by_id(conn, i, gentle=False)
            art.pop("rail", None)  # the Lambda adds its own rail
            (args.out / "articles" / f"{i}.json").write_text(json.dumps(art, ensure_ascii=False))
            year = int(art["publishedAt"][:4]) if art.get("publishedAt") else None
            # The opening is what the optional request-time judge reads (ranking.questions.opening, as in the benchmark).
            body = HTMLParser(art["bodyHtml"]).text(separator=" ", strip=True)
            ids.append(i)
            vectors.append(json.loads(vec_text))
            metas.append({"title": art["title"][:200], "source": art["source"], "year": year, "opening": questions.opening(body)})
    matrix = np.asarray(vectors, dtype=np.float32)
    assert matrix.shape == (len(ids), DIMENSIONS), matrix.shape
    np.save(args.out / "vectors.npy", matrix)
    (args.out / "ids.json").write_text(json.dumps(ids))
    (args.out / "meta.json").write_text(json.dumps(metas, ensure_ascii=False))
    print(f"wrote {len(ids)} articles and a {matrix.shape} vector file ({matrix.nbytes / 1e6:.1f} MB) to {args.out}")


if __name__ == "__main__":
    main()
