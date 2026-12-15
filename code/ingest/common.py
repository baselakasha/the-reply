"""Shared helpers: env, database, HTML cleaning, article upsert."""
import os
import re
from pathlib import Path

import nh3
import psycopg
from selectolax.lexbor import LexborHTMLParser as HTMLParser

ROOT = Path(__file__).resolve().parents[2]  # the repo root, where .env and data/ live
DSN = os.environ.get("DATABASE_URL", "postgresql://newspaper:newspaper@localhost:5432/newspaper")


def load_env() -> None:
    """Read KEY=VALUE lines from .env into os.environ (no extra dependency)."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()

ALLOWED_TAGS = {
    "p", "h2", "h3", "h4", "ul", "ol", "li", "b", "strong", "i", "em", "a",
    "blockquote", "figure", "figcaption", "img", "br", "sup", "sub",
}
ALLOWED_ATTRS = {"a": {"href"}, "img": {"src", "alt"}}


def clean_html(html: str) -> str:
    return nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRS,
        url_schemes={"http", "https", "mailto"},
    )


def html_to_text(html: str, drop_figures: bool = True) -> str:
    tree = HTMLParser(f"<div>{html}</div>")
    if drop_figures:
        for fig in tree.css("figure"):
            fig.decompose()
    root = tree.css_first("div")
    text = root.text(separator="\n", strip=True).replace("\xa0", " ") if root else ""
    return re.sub(r"\n{3,}", "\n\n", text)


def connect() -> psycopg.Connection:
    return psycopg.connect(DSN)


UPSERT = """
INSERT INTO news_articles
  (source, source_id, url, title, author, published_at, language, categories,
   body_html, body_text, word_count, license, repost_note, fetched_at)
VALUES
  (%(source)s, %(source_id)s, %(url)s, %(title)s, %(author)s, %(published_at)s, %(language)s,
   %(categories)s, %(body_html)s, %(body_text)s, %(word_count)s, %(license)s, %(repost_note)s, now())
ON CONFLICT (source, source_id) DO UPDATE SET
  url = EXCLUDED.url, title = EXCLUDED.title, author = EXCLUDED.author,
  published_at = EXCLUDED.published_at, language = EXCLUDED.language,
  categories = EXCLUDED.categories, body_html = EXCLUDED.body_html,
  body_text = EXCLUDED.body_text, word_count = EXCLUDED.word_count,
  license = EXCLUDED.license, repost_note = EXCLUDED.repost_note, fetched_at = now()
RETURNING id
"""

INSERT_IMAGE = """
INSERT INTO article_images (article_id, position, url, caption, credit, license_note)
VALUES (%s, %s, %s, %s, %s, %s)
"""


def save_article(cur: psycopg.Cursor, article: dict, images: list[dict]) -> int:
    cur.execute(UPSERT, article)
    article_id = cur.fetchone()[0]
    cur.execute("DELETE FROM article_images WHERE article_id = %s", (article_id,))
    for pos, img in enumerate(images):
        cur.execute(
            INSERT_IMAGE,
            (article_id, pos, img["url"], img.get("caption"), img.get("credit"), img.get("license_note")),
        )
    return article_id
