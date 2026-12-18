"""Export every embedded article for production: one JSON file per article and one Vectorize NDJSON file.

    uv run python -m embed.export_articles OUT_DIR [--count N]

Writes OUT_DIR/articles/{id}.json (the exact text the Worker serves from R2) and OUT_DIR/vectors.ndjson
(id, 384 numbers and title/source/year metadata, ready for `wrangler vectorize insert`). Reads the local
database only; nothing is uploaded here. Upload is a separate, explicit step: see docs/rebuild-data.md.
--count limits the export to the first N articles, for a quick test.
"""
import argparse
import json
from pathlib import Path

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from api import articles as A
from embed.workers_ai import MODEL, POOL, pick_ids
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
        cur.execute(
            "SELECT article_id FROM article_embeddings WHERE model=%s AND pooling=%s "
            "ORDER BY article_id",
            (MODEL, POOL),
        )
        chosen = set(pick_ids())  # embeddings of articles that dropped out of the top list stay local, not in the index
        ids = [r[0] for r in cur.fetchall() if r[0] in chosen][: args.count]
        lines = []
        for i in ids:
            art = A.article_by_id(conn, i, gentle=False)
            art.pop("rail", None)  # the Worker will add its own rail
            (args.out / "articles" / f"{i}.json").write_text(json.dumps(art, ensure_ascii=False))
            cur.execute(
                "SELECT embedding::text FROM article_embeddings WHERE article_id=%s AND model=%s AND pooling=%s",
                (i, MODEL, POOL),
            )
            vec = json.loads(cur.fetchone()[0])
            year = int(art["publishedAt"][:4]) if art.get("publishedAt") else None
            # The opening is what the optional request-time judge reads (ranking.questions.opening, as in the benchmark).
            body = HTMLParser(art["bodyHtml"]).text(separator=" ", strip=True)
            meta = {"title": art["title"][:200], "source": art["source"], "year": year, "opening": questions.opening(body)}
            lines.append(json.dumps({"id": str(i), "values": vec, "metadata": meta}))
    (args.out / "vectors.ndjson").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(ids)} articles and vectors to {args.out}")


if __name__ == "__main__":
    main()
