"""Global Voices ingest: English posts, no Quick Reads, politics/activism categories dropped.

    uv run python -m ingest.globalvoices [--limit N] [--no-db]

The category filter runs on the server (categories=English, categories_exclude=...), so only the
wanted posts are downloaded (~6,000, about 63 requests). Raw pages are cached in data/globalvoices/.
"""
import argparse
import html
import json
import re
import time
import datetime as dt

import httpx
from selectolax.lexbor import LexborHTMLParser

from . import common

BASE = "https://globalvoices.org/wp-json/wp/v2/"
DATA = common.ROOT / "data" / "globalvoices"
ENGLISH = 701
# Decided with the user: Quick Reads plus Politics, Governance, Digital Activism, Protest,
# Freedom of Speech, Censorship and Elections are excluded.
EXCLUDE = {"Quick Reads": 28, "Politics": 287, "Governance": 256, "Digital Activism": 1363,
           "Protest": 271, "Freedom of Speech": 227, "Censorship": 1551, "Elections": 248}
LANGUAGE_PARENT = 317
NOISE_CATEGORIES = {"English", "Weblog", "WORLD", "TOPICS", "TYPE"}
MIN_WORDS = 80
LICENSE = "CC BY 3.0"
LICENSE_REPOST = "CC BY 3.0 (partner repost, terms may differ)"

BLURB = re.compile(r"Spotlight series|support this coverage|donating here|donate here", re.I)
SERIES = re.compile(r"Spotlight series,?\s*[“\"‘']+([^”\"’']+?)[.,]?[”\"’']+", re.I)
REPOST = re.compile(r"originally (?:published|written|appeared)|republished|re-published|content partnership|"
                    r"partnership agreement|first published (?:on|in|by)|syndicat", re.I)
AUTHOR = re.compile(r"\b(?:post|story|article|piece|interview|report|essay|feature) (?:was )?(?:originally )?"
                    r"(?:written )?by ([A-Z][^,.;:()]{2,60}?)(?=,| is | was | and published| originally| for |\.|$)")
LICENSE_NOTE = re.compile(r"used with permission|fair use|public domain|CC0|CC BY[-A-Za-z0-9. ]*|Creative Commons[^.]*", re.I)
CREDIT_WORDS = re.compile(r"\b(photos?|images?|pictures?|screenshots?|credit|courtesy|illustration|cartoon|graphic|video still|via|source)\b", re.I)


class Client:
    def __init__(self) -> None:
        self.http = httpx.Client(headers={"User-Agent": "newspaper-ingest/0.1"}, timeout=90, follow_redirects=True)

    def get(self, path: str, params: dict) -> httpx.Response:
        for attempt in range(6):
            time.sleep(0.5)
            r = self.http.get(BASE + path, params=params)
            if r.status_code == 429 or r.status_code >= 500:
                wait = int(r.headers.get("Retry-After", 15 * (attempt + 1)))
                print(f"  HTTP {r.status_code}, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r
        raise RuntimeError("API kept failing")


def fetch_categories(c: Client) -> dict[int, dict]:
    cache = DATA / "categories.json"
    if cache.exists():
        return {int(k): v for k, v in json.loads(cache.read_text()).items()}
    cats, page = {}, 1
    while True:
        r = c.get("categories", {"per_page": 100, "page": page, "_fields": "id,name,parent"})
        for x in r.json():
            cats[x["id"]] = {"name": html.unescape(x["name"]), "parent": x["parent"]}
        if page >= int(r.headers["X-WP-TotalPages"]):
            break
        page += 1
    cache.write_text(json.dumps(cats))
    return cats


def fetch_posts(c: Client, limit: int | None) -> list[dict]:
    pages_dir = DATA / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    params = {"per_page": 100, "categories": ENGLISH, "categories_exclude": ",".join(map(str, EXCLUDE.values())),
              "_fields": "id,date_gmt,link,title,content,categories,author", "orderby": "id", "order": "asc"}
    posts, page, total_pages = [], 1, None
    while total_pages is None or page <= total_pages:
        cache = pages_dir / f"page-{page:04d}.json"
        if cache.exists() and total_pages is not None:
            batch = json.loads(cache.read_text())
        else:
            r = c.get("posts", {**params, "page": page})
            total_pages = int(r.headers["X-WP-TotalPages"])
            if page == 1:
                print(f"server reports {r.headers['X-WP-Total']} posts in {total_pages} pages", flush=True)
            batch = r.json()
            cache.write_text(json.dumps(batch))
        posts += batch
        if page % 10 == 0:
            print(f"  page {page}/{total_pages}", flush=True)
        if limit and len(posts) >= limit:
            return posts[:limit]
        page += 1
    return posts


def split_credit(caption: str) -> tuple[str | None, str | None]:
    """Pull photo credit and licence wording out of a caption; the full caption is kept anyway."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", caption) if s.strip()]
    lic = LICENSE_NOTE.search(caption)
    credit_parts = [s.rstrip(".") for s in sentences
                    if CREDIT_WORDS.search(s) and len(s) < 220 and not LICENSE_NOTE.fullmatch(s.rstrip("."))]
    credit = "; ".join(credit_parts[-2:]) or None
    return credit, (lic.group(0).strip().rstrip(".") if lic else None)


def transform(post: dict, cats: dict[int, dict]) -> tuple[dict, list[dict]] | None:
    tree = LexborHTMLParser(f"<div id='gv-root'>{post['content']['rendered']}</div>")
    root = tree.css_first("#gv-root")

    for bad in root.css("script, style, iframe, form, noscript, object, embed"):
        bad.decompose()

    # Intro paragraphs: pull out author / series / repost info, then drop only the series blurb.
    author = series = repost_note = None
    paragraphs = root.css("p")
    for p in paragraphs[:6]:
        text = re.sub(r"\s+", " ", p.text()).strip()
        if not text:
            continue
        if not author:
            m = AUTHOR.search(text)
            if m:
                author = m.group(1).strip()
        if BLURB.search(text) and len(text.split()) < 90:
            m = SERIES.search(text)
            if m and not series:
                series = m.group(1).strip()
            if REPOST.search(text) and not BLURB.search(text.split(".")[0]):
                repost_note = repost_note or text
            p.decompose()
        elif REPOST.search(text) and len(text.split()) < 80 and not repost_note:
            repost_note = text  # attribution stays in the body; copied to repost_note too

    for p in root.css("p"):  # stray donation lines anywhere else
        text = re.sub(r"\s+", " ", p.text()).strip()
        if re.search(r"support this coverage|donating here|donate here", text, re.I) and len(text.split()) < 40:
            p.decompose()

    # Photos: wp-caption block -> figure; bare <img> -> figure. Keep url, caption, credit, licence.
    # selectolax treats strings given to replace_with as text, so swap in placeholders and
    # substitute the real <figure> markup after serializing.
    images: list[dict] = []
    figures: dict[str, str] = {}

    def placeholder(img, caption: str) -> str:
        src = (img.attributes.get("src") or "").strip()
        if not src.startswith("http"):
            return ""
        credit, lic = split_credit(caption) if caption else (None, None)
        images.append({"url": src, "caption": caption or None, "credit": credit, "license_note": lic})
        alt = html.escape((img.attributes.get("alt") or caption or "")[:300], quote=True)
        cap = f"<figcaption>{html.escape(caption)}</figcaption>" if caption else ""
        token = f"@@FIG{len(figures)}@@"
        figures[token] = f'<figure><img src="{html.escape(src, quote=True)}" alt="{alt}">{cap}</figure>'
        return token

    for box in root.css("div.wp-caption"):
        img = box.css_first("img")
        cap_node = box.css_first(".wp-caption-text")
        caption = re.sub(r"\s+", " ", cap_node.text()).strip() if cap_node else ""
        box.replace_with(placeholder(img, caption) if img else "")
    for img in root.css("img"):
        parent = img.parent
        token = placeholder(img, "")
        if parent is not None and parent.tag == "a" and len(parent.text(strip=True)) == 0:
            parent.replace_with(token)
        else:
            img.replace_with(token)

    body_html = root.inner_html
    for token, fig in figures.items():
        body_html = re.sub(rf"(?:<p>\s*)?{token}(?:\s*</p>)?", lambda _m, f=fig: f, body_html)
    body_html = common.clean_html(body_html)
    body_html = re.sub(r"<p>\s*</p>", "", body_html).strip()
    text = common.html_to_text(body_html)
    words = len(text.split())
    if words < MIN_WORDS:
        return None

    names = []
    for cid in post["categories"]:
        info = cats.get(cid)
        if not info or info["name"] in NOISE_CATEGORIES or info["parent"] == LANGUAGE_PARENT:
            continue
        names.append(info["name"])
    if series:
        names.append(f"Spotlight: {series}")

    published = dt.datetime.fromisoformat(post["date_gmt"]).replace(tzinfo=dt.timezone.utc)
    article = {
        "source": "globalvoices", "source_id": str(post["id"]), "url": post["link"],
        "title": html.unescape(re.sub(r"<[^>]+>", "", post["title"]["rendered"])).strip(),
        "author": author, "published_at": published, "language": "en", "categories": names,
        "body_html": body_html, "body_text": text, "word_count": words,
        "license": LICENSE_REPOST if repost_note else LICENSE, "repost_note": repost_note,
    }
    return article, images


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="only the first N posts (for testing)")
    ap.add_argument("--no-db", action="store_true", help="convert and print samples, write nothing")
    args = ap.parse_args()

    DATA.mkdir(parents=True, exist_ok=True)
    c = Client()
    cats = fetch_categories(c)
    posts = fetch_posts(c, args.limit)
    print(f"fetched {len(posts)} posts")

    rows, short = [], 0
    for p in posts:
        res = transform(p, cats)
        if res is None:
            short += 1
        else:
            rows.append(res)
    with_author = sum(1 for a, _ in rows if a["author"])
    reposts = sum(1 for a, _ in rows if a["repost_note"])
    n_img = sum(len(i) for _, i in rows)
    print(f"converted {len(rows)}; skipped short (<{MIN_WORDS} words): {short}; "
          f"author found: {with_author}; partner reposts: {reposts}; images: {n_img}")

    if args.no_db:
        for art, imgs in rows[:3]:
            print("\n=====", art["title"], "|", art["author"], "|", art["published_at"].date(), "|", art["license"])
            print("categories:", art["categories"])
            print("repost_note:", art["repost_note"])
            print(art["body_html"][:1400])
            print("images:", imgs[:2])
        return

    with common.connect() as conn:
        with conn.cursor() as cur:
            for n, (art, imgs) in enumerate(rows, 1):
                common.save_article(cur, art, imgs)
                if n % 1000 == 0:
                    conn.commit()
                    print(f"  saved {n}/{len(rows)}", flush=True)
        conn.commit()
    print(f"done: {len(rows)} Global Voices articles saved")


if __name__ == "__main__":
    main()
