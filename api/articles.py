"""Reading articles from Postgres. Returns plain dicts so the HTTP layer stays thin.

There is no search yet: every pick is random. `gentle` keeps only articles whose `grim` score is
below 0.3 (only the top-ranked ~10k articles have one). `well_known` keeps articles scoring above
0.8 on famous_figure or major_event.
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

SUMMARY_SQL = "SELECT id, source, title, published_at FROM news_articles WHERE id = %s"


def _pick_ids(cur, n: int, gentle: bool, well_known: bool, exclude: int | None) -> list[int]:
    joins, wheres = [], []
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
    cur.execute(sql, {"n": n, "exclude": exclude})
    return [row["id"] for row in cur.fetchall()]


def _summary(row: dict) -> dict:
    return {
        "id": row["id"],
        "source": row["source"],
        "title": row["title"],
        "publishedAt": row["published_at"].isoformat() if row["published_at"] else None,
    }


def _load(cur, article_id: int, gentle: bool) -> dict | None:
    cur.execute(ARTICLE_SQL, (article_id,))
    row = cur.fetchone()
    if row is None:
        return None
    cur.execute(IMAGES_SQL, (article_id,))
    images = cur.fetchall()
    # Placeholder rails until vector search exists: two other random articles.
    rail_ids = _pick_ids(cur, 2, gentle, False, exclude=article_id)
    rail = []
    for rid in rail_ids:
        cur.execute(SUMMARY_SQL, (rid,))
        rail.append(_summary(cur.fetchone()))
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
        "rail": {
            "otherSide": rail[0] if len(rail) > 0 else None,
            "mightWonder": rail[1] if len(rail) > 1 else None,
        },
    }


def random_article(conn: psycopg.Connection, gentle: bool = False, well_known: bool = False) -> dict | None:
    """One random article with its photos and rail stories, or None if nothing qualifies."""
    with conn.cursor(row_factory=dict_row) as cur:
        ids = _pick_ids(cur, 1, gentle, well_known, exclude=None)
        return _load(cur, ids[0], gentle) if ids else None


def article_by_id(conn: psycopg.Connection, article_id: int, gentle: bool = False) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        if gentle:
            cur.execute(
                "SELECT 1 FROM article_scores WHERE article_id = %s AND question = 'grim' AND value < %s",
                (article_id, LIGHT),
            )
            if cur.fetchone() is None:
                return None  # not light (or not scored): never shown in the gentle edition
        return _load(cur, article_id, gentle)
