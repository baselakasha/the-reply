"""Embed the same articles as embed.workers_ai with Amazon Titan Text Embeddings V2 on Bedrock.

    uv run python -m embed.bedrock --limit 100     # sample: measures tokens per article and the cost
    uv run python -m embed.bedrock                 # all 12,500 chosen articles, resumable

Needs AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_DEFAULT_REGION in the root .env (the region must offer Titan V2;
eu-west-2 does). Article text (public Wikinews and Global Voices) is sent to Bedrock in your own AWS account. Vectors go
to a separate table, article_embeddings_titan, so the Cloudflare vectors stay untouched. Titan takes one text per call,
so calls run in a small thread pool.
"""
import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import boto3
from botocore.config import Config

from embed.workers_ai import CHARS, pick_ids
from ingest import common

MODEL = "amazon.titan-embed-text-v2:0"
DIMENSIONS = 512  # 12,500 x 512 floats = 25.6 MB: small enough to ship inside the Lambda
PRICE_PER_1K_TOKENS = 0.00002  # USD, Titan Text Embeddings V2 on-demand; check the Bedrock pricing page

DDL = f"""
CREATE TABLE IF NOT EXISTS article_embeddings_titan (
    article_id  BIGINT NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    model       TEXT NOT NULL,
    tokens      INTEGER NOT NULL,
    embedding   vector({DIMENSIONS}) NOT NULL,
    embedded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (article_id, model)
)"""


def embed_one(client, text: str) -> tuple[list[float], int]:
    body = json.dumps({"inputText": text, "dimensions": DIMENSIONS, "normalize": True})
    r = client.invoke_model(modelId=MODEL, body=body, contentType="application/json", accept="application/json")
    data = json.loads(r["body"].read())
    if len(data["embedding"]) != DIMENSIONS:
        raise RuntimeError("unexpected embedding shape")
    return data["embedding"], data["inputTextTokenCount"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="embed at most this many (for a test)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--source", default=None, help="embed every article of this source instead of the chosen 12,500")
    args = ap.parse_args()
    common.load_env()
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"):
        if not os.environ.get(name):
            raise SystemExit(f"Set {name} in .env. Nothing was sent.")
    client = boto3.client(
        "bedrock-runtime",
        region_name=os.environ["AWS_DEFAULT_REGION"],
        config=Config(retries={"max_attempts": 8, "mode": "adaptive"}, max_pool_connections=args.workers),
    )

    with common.connect() as conn, conn.cursor() as cur:
        cur.execute(DDL)
        conn.commit()
        if args.source:
            cur.execute("SELECT id FROM news_articles WHERE source=%s ORDER BY id", (args.source,))
            ids = [r[0] for r in cur.fetchall()]
        else:
            ids = pick_ids()
        cur.execute("SELECT article_id FROM article_embeddings_titan WHERE model=%s", (MODEL,))
        done_ids = {r[0] for r in cur.fetchall()}
        todo = [i for i in ids if i not in done_ids]
        if args.limit:
            todo = todo[: args.limit]
        print(f"{len(ids)} chosen, {len(done_ids & set(ids))} already embedded, {len(todo)} to do", flush=True)

        done, tokens, t0 = 0, 0, time.time()
        step = args.workers * 8
        with ThreadPoolExecutor(args.workers) as pool:
            for i in range(0, len(todo), step):
                chunk = todo[i : i + step]
                cur.execute("SELECT id, title, left(body_text, %s) FROM news_articles WHERE id = ANY(%s)", (CHARS, chunk))
                rows = cur.fetchall()
                try:
                    results = list(pool.map(lambda r: embed_one(client, f"{r[1]}\n\n{r[2]}"), rows))
                except Exception as e:  # stop cleanly; the run is resumable
                    print(f"stopped after {done} articles: {type(e).__name__}: {e}", flush=True)
                    break
                cur.executemany(
                    "INSERT INTO article_embeddings_titan (article_id, model, tokens, embedding) "
                    "VALUES (%s,%s,%s,%s::vector) ON CONFLICT DO NOTHING",
                    [
                        (rid, MODEL, n, "[" + ",".join(f"{x:.6f}" for x in v) + "]")
                        for (rid, _, _), (v, n) in zip(rows, results)
                    ],
                )
                conn.commit()
                done += len(rows)
                tokens += sum(n for _, n in results)
                print(f"  {done}/{len(todo)} embedded, {time.time() - t0:.0f}s", flush=True)

        if done:
            avg = tokens / done
            print(f"this run: {done} articles, {tokens} tokens, {avg:.0f} per article, about ${tokens / 1000 * PRICE_PER_1K_TOKENS:.4f}")
            print(f"projected for {len(ids)} articles: {avg * len(ids) / 1e6:.1f}M tokens, about ${avg * len(ids) / 1000 * PRICE_PER_1K_TOKENS:.2f}")


if __name__ == "__main__":
    main()
