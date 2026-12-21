"""Try a remark on your own machine: the closest articles from one source, beside what the live set would give.

    uv run python -m embed.try_remark "My cat keeps pushing things off the table"

Similarity only (no judge). The remark is sent to Bedrock in your own AWS account; it costs a fraction of a cent.
"""
import argparse
import os

import boto3

from embed.bedrock import MODEL, embed_one
from embed.workers_ai import pick_ids
from ingest import common

SQL = """
SELECT 1 - (e.embedding <=> %s::vector), a.title FROM article_embeddings_titan e
JOIN news_articles a ON a.id = e.article_id
WHERE e.model = %s AND {where} ORDER BY e.embedding <=> %s::vector LIMIT 3
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("remark")
    ap.add_argument("--source", default="theconversation")
    args = ap.parse_args()
    common.load_env()
    client = boto3.client("bedrock-runtime", region_name=os.environ["AWS_DEFAULT_REGION"])
    vector, _ = embed_one(client, args.remark)
    query = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
    with common.connect() as conn, conn.cursor() as cur:
        for heading, where, value in (
            (args.source, "a.source = %s", args.source),
            ("live set", "a.id = ANY(%s)", pick_ids()),
        ):
            cur.execute(SQL.format(where=where), (query, MODEL, value, query))
            print(f"\n{heading}")
            for score, title in cur.fetchall():
                print(f"  {score:.2f}  {title}")


if __name__ == "__main__":
    main()
