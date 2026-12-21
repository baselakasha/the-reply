"""Add today's new articles to the live site. No database: the live index in S3 says what is already there.

    uv run python -m pipeline.daily                          what .github/workflows/import.yml runs every day
    uv run python -m pipeline.daily --dry-run --no-feeds     list what would be judged; spends and writes nothing

1. Read the vectors and vectors/imported.json ({url: article id, or 0 if the grim filter rejected it}) from S3.
2. Fetch The Conversation's feeds and the newest Global Voices posts, with the same rules as the two importers.
3. Keep the ones not imported yet, drop grim ones (TypeSafe), embed the rest (Bedrock Titan).
4. Upload the article files, then the grown vectors, then imported.json. The deploy workflow ships them.

Needs ARTICLES_BUCKET, AWS credentials and TYPE_SAFE_KEY. A later export from a local database replaces the vectors;
anything added here and missing from that export is simply imported again on the next run, if a source still lists it.
"""
import argparse
import datetime as dt
import io
import json
import os
import sys
from pathlib import Path

import numpy as np

from ingest import common, conversation, globalvoices
from ranking import questions as q

FILES = ("vectors.npy", "ids.json", "meta.json", "imported.json")
# The vectors ship inside the Lambda zip, which may not pass 50 MB. 12,500 articles is known to fit.
MAX_ARTICLES = 12_000
GV_DAYS = 14  # how far back to look for Global Voices posts: longer than any likely gap between runs
CHARS = 1800  # how much of an article is embedded, as in embed.workers_ai


def conversation_articles(fetch: bool) -> list[tuple[dict, list[dict]]]:
    if fetch:
        sys.path.insert(0, str(common.ROOT / "scripts"))
        from fetch_conversation import download

        paths = download()
    else:
        paths = list(conversation.DATA.glob("*.atom"))
    return [(a, a.pop("images")) for a in conversation.read_feeds(paths)]


def global_voices_articles(today: dt.date) -> list[tuple[dict, list[dict]]]:
    globalvoices.DATA.mkdir(parents=True, exist_ok=True)
    client = globalvoices.Client()
    categories = globalvoices.fetch_categories(client)
    params = {
        "per_page": 100, "categories": globalvoices.ENGLISH,
        "categories_exclude": ",".join(map(str, globalvoices.EXCLUDE.values())),
        "after": f"{today - dt.timedelta(days=GV_DAYS)}T00:00:00", "orderby": "id", "order": "asc",
        "_fields": "id,date_gmt,link,title,content,categories,author",
    }
    posts, page, pages = [], 1, 1
    while page <= pages:
        response = client.get("posts", {**params, "page": page})
        pages = int(response.headers["X-WP-TotalPages"])
        posts += response.json()
        page += 1
    return [result for post in posts if (result := globalvoices.transform(post, categories))]


def not_imported(found: list, imported: dict, ids: set) -> list:
    """Drop what is live or was rejected. A recorded id that is no longer in the index counts as missing."""
    new, seen = [], set()
    for article, images in found:
        url = article["url"]
        known = url in imported and (imported[url] == 0 or imported[url] in ids)
        if not known and url not in seen:
            new.append((article, images))
            seen.add(url)
    return new


def article_json(article_id: int, article: dict, images: list[dict]) -> dict:
    """The same shape as api.articles serves, without the rail the Lambda adds."""
    published = article["published_at"]
    if isinstance(published, str):
        published = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
    return {
        "id": article_id, "source": article["source"], "url": article["url"], "title": article["title"],
        "author": article["author"], "publishedAt": published.isoformat(), "categories": article["categories"],
        "bodyHtml": article["body_html"], "wordCount": article["word_count"], "license": article["license"],
        "repostNote": article["repost_note"],
        "images": [
            {"url": i["url"], "caption": i.get("caption"), "credit": i.get("credit"), "licenseNote": i.get("license_note")}
            for i in images
        ],
    }


def add(vectors, ids: list[int], meta: list[dict], imported: dict, new: list, is_grim, embed):
    """Judge and embed each new article. Returns (vectors, ids, meta, imported, article files, rejected titles).

    A failure in the judge or the embedder leaves that article out entirely, so the next run tries it again.
    """
    ids, meta, imported = list(ids), list(meta), dict(imported)
    rows, files, rejected = [], {}, []
    next_id = max(ids, default=0) + 1
    for article, images in new:
        if len(ids) >= MAX_ARTICLES:
            print(f"::warning::the index is full ({MAX_ARTICLES} articles); the rest were not added")
            break
        try:
            if is_grim(article):
                imported[article["url"]] = 0
                rejected.append(article["title"])
                continue
            vector = embed(f"{article['title']}\n\n{article['body_text'][:CHARS]}")
        except Exception as error:
            print(f"::warning::skipped for now ({type(error).__name__}): {article['title'][:80]}")
            continue
        record = article_json(next_id, article, images)
        files[next_id] = record
        rows.append(vector)
        ids.append(next_id)
        meta.append({"title": record["title"][:200], "source": record["source"], "year": int(record["publishedAt"][:4]),
                     "opening": q.opening(article["body_text"])})
        imported[article["url"]] = next_id
        next_id += 1
    if rows:
        vectors = np.vstack([vectors, np.asarray(rows, dtype=np.float32)])
    return vectors, ids, meta, imported, files, rejected


def judge():
    from ranking import score_extra

    client = score_extra.client_ctx()

    def is_grim(article: dict) -> bool:
        asked = {**article, "id": 0, "body_text": article["body_text"][:3000]}
        _, rows, info, _ = score_extra.ask(client, asked)
        if rows is None:
            raise RuntimeError(info)
        return next(value for _, name, _, value in rows if name == "grim") >= q.NO

    return is_grim


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="list new articles; no judge, no embedding, no upload")
    ap.add_argument("--no-feeds", action="store_true", help="use the Conversation feeds already in data/conversation")
    args = ap.parse_args()

    import boto3

    from embed.bedrock import embed_one

    common.load_env()
    bucket = os.environ["ARTICLES_BUCKET"]
    s3 = boto3.client("s3")
    raw = {name: s3.get_object(Bucket=bucket, Key=f"vectors/{name}")["Body"].read() for name in FILES}
    vectors = np.load(io.BytesIO(raw["vectors.npy"]))
    ids, meta, imported = (json.loads(raw[name]) for name in FILES[1:])
    if not len(vectors) == len(ids) == len(meta):
        raise SystemExit(f"The live index is out of step ({len(vectors)}, {len(ids)}, {len(meta)}). Nothing was changed.")

    found, failed = [], []
    today = dt.datetime.now(dt.UTC).date()
    for name, source in (("The Conversation", lambda: conversation_articles(not args.no_feeds)),
                         ("Global Voices", lambda: global_voices_articles(today))):
        try:
            got = source()
            print(f"{name}: {len(got)} articles listed")
            found += got
        except Exception as error:  # one source being down must not stop the other
            print(f"::error::{name} could not be fetched: {type(error).__name__}: {error}")
            failed.append(name)

    new = not_imported(found, imported, set(ids))
    print(f"{len(new)} not imported yet (live: {len(ids)})")
    if args.dry_run:
        for article, _ in new[:20]:
            print(f"  {article['source']}: {article['title'][:90]}")
    elif new:
        client = boto3.client("bedrock-runtime")
        vectors, ids, meta, imported, files, rejected = add(
            vectors, ids, meta, imported, new, judge(), lambda text: embed_one(client, text)[0])
        for article_id, record in files.items():
            s3.put_object(Bucket=bucket, Key=f"articles/{article_id}.json", ContentType="application/json",
                          Body=json.dumps(record, ensure_ascii=False).encode())
        if files:
            buffer = io.BytesIO()
            np.save(buffer, vectors)
            for name, body in (("vectors.npy", buffer.getvalue()), ("ids.json", json.dumps(ids).encode()),
                               ("meta.json", json.dumps(meta, ensure_ascii=False).encode())):
                s3.put_object(Bucket=bucket, Key=f"vectors/{name}", Body=body)
        s3.put_object(Bucket=bucket, Key="vectors/imported.json", Body=json.dumps(imported).encode())
        print(f"added {len(files)}, rejected as grim {len(rejected)}, live now {len(ids)}")
        for record in files.values():
            print(f"  + {record['source']}: {record['title'][:90]}")
        for title in rejected:
            print(f"  - grim: {title[:90]}")
        if os.environ.get("GITHUB_OUTPUT"):
            with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
                out.write(f"added={len(files)}\n")
    if failed:
        raise SystemExit(f"Failed to fetch: {', '.join(failed)}")


if __name__ == "__main__":
    main()
