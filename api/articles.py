"""Reading articles from Postgres. Returns plain dicts so the HTTP layer stays thin.

There is no comment matching yet: the main pick is random, but only among articles that have an
embedding (the same 12,500 that go to Cloudflare). `gentle` keeps only articles whose `grim` score
is below 0.3. `well_known` keeps articles scoring above 0.8 on famous_figure or major_event.
"You might also wonder" shows the nearest articles by embedding similarity.
"""
import psycopg
from psycopg.rows import dict_row

LIGHT = 0.3  # grim below this = light (ranking/questions.py NO)
WELL_KNOWN = 0.8

ARTICLE_SQL = """
SELECT id, source, url, title, author, published_at, categories, body_html,
       word_count, license, repost_note
FROM news_articles WHERE id = %s
"""

IMAGES_SQL = """
SELECT url, caption, credit, license_note
FROM article_images WHERE article_id = %s ORDER BY position
"""

# Must match embed/workers_ai.py (not imported: the API image does not contain that package).
EMBED_MODEL = "@cf/baai/bge-small-en-v1.5"
EMBED_POOLING = "cls"
NEARBY = 3

NEARBY_SQL = """
WITH src AS (
    SELECT embedding FROM article_embeddings WHERE article_id = %(id)s AND model = %(model)s AND pooling = %(pooling)s
)
SELECT n.id, n.source, n.title, n.published_at
FROM src, article_embeddings e JOIN news_articles n ON n.id = e.article_id
WHERE e.model = %(model)s AND e.pooling = %(pooling)s AND e.article_id <> %(id)s
ORDER BY e.embedding <=> src.embedding
LIMIT %(n)s
"""


def _nearby(cur, article_id: int) -> list[dict]:
    """The articles closest in meaning to this one. Empty if this article has no embedding."""
    cur.execute(NEARBY_SQL, {"model": EMBED_MODEL, "pooling": EMBED_POOLING, "id": article_id, "n": NEARBY})
    return [_summary(row) for row in cur.fetchall()]


def _pick_ids(cur, n: int, gentle: bool, well_known: bool, exclude: int | None) -> list[int]:
    joins = ["JOIN article_embeddings emb ON emb.article_id = a.id AND emb.model = %(model)s AND emb.pooling = %(pooling)s"]
    wheres = []
    if gentle:
        joins.append("JOIN article_scores g ON g.article_id = a.id AND g.question = 'grim'")
        wheres.append(f"g.value < {LIGHT}")
    if well_known:
        joins.append(
            "JOIN (SELECT article_id, max(value) AS v FROM article_scores "
            "WHERE question IN ('famous_figure', 'major_event') GROUP BY article_id) k "
            "ON k.article_id = a.id"
        )
        wheres.append(f"k.v > {WELL_KNOWN}")
    if exclude is not None:
        wheres.append("a.id <> %(exclude)s")
    where = ("WHERE " + " AND ".join(wheres)) if wheres else ""
    # Pick ids only, so the random sort never has to read article bodies.
    sql = f"SELECT DISTINCT a.id, random() AS r FROM news_articles a {' '.join(joins)} {where} ORDER BY r LIMIT %(n)s"
    cur.execute(sql, {"n": n, "exclude": exclude, "model": EMBED_MODEL, "pooling": EMBED_POOLING})
    return [row["id"] for row in cur.fetchall()]


def _summary(row: dict) -> dict:
    return {
        "id": row["id"],
        "source": row["source"],
        "title": row["title"],
        "publishedAt": row["published_at"].isoformat() if row["published_at"] else None,
    }


def _load(cur, article_id: int) -> dict | None:
    cur.execute(ARTICLE_SQL, (article_id,))
    row = cur.fetchone()
    if row is None:
        return None
    cur.execute(IMAGES_SQL, (article_id,))
    images = cur.fetchall()
    return {
        "id": row["id"],
        "source": row["source"],
        "url": row["url"],
        "title": row["title"],
        "author": row["author"],
        "publishedAt": row["published_at"].isoformat() if row["published_at"] else None,
        "categories": row["categories"],
        "bodyHtml": row["body_html"],
        "wordCount": row["word_count"],
        "license": row["license"],
        "repostNote": row["repost_note"],
        "images": [
            {
                "url": i["url"],
                "caption": i["caption"],
                "credit": i["credit"],
                "licenseNote": i["license_note"],
            }
            for i in images
        ],
        "rail": {"nearby": _nearby(cur, article_id)},
    }


def random_article(conn: psycopg.Connection, gentle: bool = False, well_known: bool = False) -> dict | None:
    """One random article with its photos and rail stories, or None if nothing qualifies."""
    with conn.cursor(row_factory=dict_row) as cur:
        ids = _pick_ids(cur, 1, gentle, well_known, exclude=None)
        return _load(cur, ids[0]) if ids else None


def article_by_id(conn: psycopg.Connection, article_id: int, gentle: bool = False) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        if gentle:
            cur.execute(
                "SELECT 1 FROM article_scores WHERE article_id = %s AND question = 'grim' AND value < %s",
                (article_id, LIGHT),
            )
            if cur.fetchone() is None:
                return None  # not light (or not scored): never shown in the gentle edition
        return _load(cur, article_id)
