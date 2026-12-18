"""Embed the best light articles with Workers AI until the free daily limit, then stop.

    uv run python -m embed.workers_ai --limit 5      # tiny test
    uv run python -m embed.workers_ai                # embed the top 12,500, resumable

Needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env. Article text (public Wikinews and
Global Voices) is sent to Cloudflare; the token is never printed. Re-run the next day to continue.
"""
import argparse
import os
import time

import httpx

from ingest import common
from ranking import questions as q
from ranking import rank as R

MODEL = "@cf/baai/bge-small-en-v1.5"
POOL = "cls"  # the default, "mean", is not compatible with cls vectors
TARGET = 12_500  # 12,500 x 384 = 4.8M of the free 5M Vectorize dimensions
LIGHT = 0.3
CHARS = 1800  # about 400 tokens: title plus the opening, under the 512-token cap

DDL = """
CREATE TABLE IF NOT EXISTS article_embeddings (
    article_id BIGINT NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    model      TEXT NOT NULL,
    pooling    TEXT NOT NULL,
    embedding  vector(384) NOT NULL,
    embedded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (article_id, model, pooling)
)"""


# Source categories that are over-represented in the archive (Global Voices has a very productive Trinidad & Tobago
# desk): only this many of each are indexed, the most reply-worthy ones.
CATEGORY_CAPS = {"Trinidad & Tobago": 50}


def pick_ids() -> list[int]:
    rows = [r for r in R.load() if r["answers"].get("grim", 1.0) < LIGHT]  # already sorted best first
    for category, cap in CATEGORY_CAPS.items():
        members = [r for r in rows if category in r.get("categories", [])]
        best = sorted(members, key=lambda r: -q.reply_rank(r["answers"]) if "everyday" in r["answers"] else 0)[:cap]
        drop = {r["id"] for r in members} - {r["id"] for r in best}
        rows = [r for r in rows if r["id"] not in drop]
    return [r["id"] for r in rows[:TARGET]]


def embed(client: httpx.Client, url: str, texts: list[str]) -> list[list[float]]:
    r = client.post(url, json={"text": texts, "pooling": POOL})
    if r.status_code != 200:
        errs = r.json().get("errors") if r.headers.get("content-type", "").startswith("application/json") else None
        raise RuntimeError(f"HTTP {r.status_code}: {errs}")
    data = r.json()["result"]["data"]
    if len(data) != len(texts) or any(len(v) != 384 for v in data):
        raise RuntimeError("unexpected embedding shape")
    return data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="embed at most this many (for a test)")
    ap.add_argument("--batch", type=int, default=20)
    args = ap.parse_args()
    common.load_env()
    acct, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not acct or not token:
        raise SystemExit("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env. Nothing was sent.")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{MODEL}"

    ids = pick_ids()
    with common.connect() as conn, conn.cursor() as cur:
        cur.execute(DDL)
        conn.commit()
        cur.execute("SELECT article_id FROM article_embeddings WHERE model=%s AND pooling=%s", (MODEL, POOL))
        done_ids = {r[0] for r in cur.fetchall()}
        todo = [i for i in ids if i not in done_ids]
        if args.limit:
            todo = todo[: args.limit]
        print(f"{len(ids)} chosen, {len(done_ids & set(ids))} already embedded, {len(todo)} to do", flush=True)

        done, t0 = 0, time.time()
        with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=60) as client:
            for i in range(0, len(todo), args.batch):
                chunk = todo[i : i + args.batch]
                cur.execute("SELECT id, title, left(body_text, %s) FROM news_articles WHERE id = ANY(%s)", (CHARS, chunk))
                rows = cur.fetchall()
                texts = [f"{t}\n\n{b}" for _, t, b in rows]
                try:
                    vecs = embed(client, url, texts)
                except RuntimeError as e:
                    print(f"stopped after {done} articles: {e}", flush=True)
                    print("If this is the daily free limit, run the same command again after 00:00 UTC.")
                    break
                cur.executemany(
                    "INSERT INTO article_embeddings (article_id, model, pooling, embedding) VALUES (%s,%s,%s,%s::vector) "
                    "ON CONFLICT DO NOTHING",
                    [(rid, MODEL, POOL, "[" + ",".join(f"{x:.6f}" for x in v) + "]") for (rid, _, _), v in zip(rows, vecs)],
                )
                conn.commit()
                done += len(rows)
                if (i // args.batch) % 10 == 0:
                    print(f"  {done}/{len(todo)} embedded, {time.time() - t0:.0f}s", flush=True)
        print(f"finished this run: {done} embedded ({len(done_ids & set(ids)) + done}/{len(ids)} total)")


if __name__ == "__main__":
    main()
