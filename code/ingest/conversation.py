"""The Conversation ingest: articles from the Atom feeds saved by scripts/fetch_conversation.py. No network.

    uv run python -m ingest.conversation [--dry-run]

Their republishing rules (https://theconversation.com/uk/republishing-guidelines) shape what is kept:
the text is not edited, every author is credited with their institution, the article links back to the original, and
their page view counter (a 1x1 image in the text) stays in. Their photos are licensed separately, so figures, images
and embeds are dropped. The licence is CC BY-ND 4.0. The US and Europe general feeds are left out (mostly politics).
"""
import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import nh3
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from . import common

DATA = common.ROOT / "data" / "conversation"
NS = {"a": "http://www.w3.org/2005/Atom"}
LICENSE = "CC BY-ND 4.0"
COUNTER = "https://counter.theconversation.com/"
SKIP_FEEDS = {"us", "europe"}
FILENAME = re.compile(r"^\d{4}-\d{2}-\d{2}-(.+)\.atom$")
TAGS = common.ALLOWED_TAGS | {"span", "hr"}
ATTRS = {"a": {"href"}, "img": {"src", "alt", "width", "height"}}


def category(feed: str) -> str:
    """'au-arts' -> 'Arts'; the general UK feed is 'General'."""
    return feed.split("-", 1)[1].capitalize() if "-" in feed else "General"


def clean_body(html: str) -> str:
    """Remove what may not be republished (photos, embeds) and unsafe markup. The words and the counter stay."""
    tree = HTMLParser(html)
    for node in tree.css("figure, iframe, audio, video"):
        node.decompose()
    for img in tree.css("img"):
        if not (img.attributes.get("src") or "").startswith(COUNTER):
            img.decompose()
    return nh3.clean(tree.body.inner_html, tags=TAGS, attributes=ATTRS, url_schemes={"http", "https", "mailto"})


def convert(entry: ET.Element) -> dict | None:
    content = entry.findtext("a:content", "", NS)
    link = next((l.get("href") for l in entry.findall("a:link", NS) if l.get("rel") == "alternate"), None)
    number = re.search(r"article/(\d+)$", entry.findtext("a:id", "", NS))
    if not (content and link and number):
        return None
    body_html = clean_body(content)
    if COUNTER not in body_html:  # their rules require it: better no article than one without it
        return None
    body_text = common.html_to_text(body_html)
    authors = [a.findtext("a:name", "", NS).strip() for a in entry.findall("a:author", NS)]
    return {
        "source": "theconversation", "source_id": number.group(1), "url": link,
        "title": entry.findtext("a:title", "", NS).strip(), "author": "; ".join(a for a in authors if a) or None,
        "published_at": entry.findtext("a:published", "", NS), "language": "en", "categories": [],
        "body_html": body_html, "body_text": body_text, "word_count": len(body_text.split()),
        "license": LICENSE, "repost_note": None,
    }


def read_feeds(paths: list[Path]) -> list[dict]:
    """One article per id. An article in several feeds gets each feed's category; the newest file's text wins."""
    articles: dict[str, dict] = {}
    for path in sorted(paths):
        name = FILENAME.match(path.name)
        if not name or name.group(1) in SKIP_FEEDS:
            continue
        for entry in ET.parse(path).getroot().findall("a:entry", NS):
            article = convert(entry)
            if article is None:
                continue
            seen = articles.get(article["source_id"], {}).get("categories", [])
            article["categories"] = sorted({*seen, category(name.group(1))})
            articles[article["source_id"]] = article
    return list(articles.values())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="count what would be saved, write nothing")
    args = ap.parse_args()
    articles = read_feeds(list(DATA.glob("*.atom")))
    print(f"{len(articles)} articles from {DATA}")
    if args.dry_run or not articles:
        return
    with common.connect() as conn, conn.cursor() as cur:
        for article in articles:
            common.save_article(cur, article, [])
    print("saved")


if __name__ == "__main__":
    main()
