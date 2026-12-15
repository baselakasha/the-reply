"""Wikinews ingest: category membership from the API, text from the dump, photo credits from Commons.

    uv run python -m ingest.wikinews [--limit N] [--no-db]

Steps (each cached in data/wikinews/, so a stopped run resumes):
  1. download the dump           (~47 MB)
  2. category membership          (API, ~300 requests; categories are applied by templates)
  3. convert wikitext -> HTML     (local)
  4. image URL / credit / licence (API, 50 files per request)
  5. upsert into Postgres
"""
import argparse
import bz2
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

import httpx
import mwparserfromhell as mw
from mwparserfromhell.nodes import (Comment, ExternalLink, Heading, HTMLEntity, Tag,
                                    Template, Text, Wikilink)

from . import common

DUMP_URL = "https://dumps.wikimedia.org/enwikinews/latest/enwikinews-latest-pages-articles.xml.bz2"
DATA = common.ROOT / "data" / "wikinews"
DUMP = DATA / "enwikinews-latest-pages-articles.xml.bz2"
API = "https://en.wikinews.org/w/api.php"

# Originally {"Elections", "Economy and business", "Transport", "Weather", "Education"} were dropped
# as dry, but that also removed famous news (e.g. "Barack Obama elected 44th President", "Trump wins
# 2024 U.S. presidential election", plane crashes, hurricanes). On 13 Dec 2026 the user chose to keep
# everything and let the Jev ranking (ranking/) sort out the dry articles instead.
DROP_CATEGORIES: set[str] = set()
STRUCTURAL = {"Published", "Archived", "Public domain articles", "AutoArchived"}
MIN_WORDS = 80
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_CATEGORY = re.compile(rf"^(?:\d{{4}}|(?:{MONTHS}) \d{{1,2}}, \d{{4}})$")
END_MARKERS = re.compile(
    r"\{\{\s*haveyoursay|^=+\s*(?:Sources?|Sister links|Related news|Related articles|External links|See also)\s*=+\s*$",
    re.I | re.M,
)
IMAGE_OPTIONS = re.compile(
    r"^(thumb|thumbnail|frame|framed|frameless|left|right|center|centre|none|border|"
    r"upright(=.*)?|\d+x?\d*px|x\d+px|alt=.*|link=.*|class=.*|page=.*|baseline|middle|sub|super|top|bottom|text-top|text-bottom)$",
    re.I,
)
CREDIT_TEMPLATES = {"image source", "image", "image credit", "imagesource", "photo credit", "photo"}
DROP_TEMPLATES_PREFIX = ("archived", "archive")
WNI_EMPTY = "Wikinews"


def make_client() -> httpx.Client:
    contact = os.environ.get("WIKIMEDIA_CONTACT", "")
    ua = f"newspaper-ingest/0.1 ({contact})" if contact else "newspaper-ingest/0.1"
    return httpx.Client(headers={"User-Agent": ua}, timeout=60, follow_redirects=True)


class Api:
    """Wikimedia API with the documented limits: one request at a time, about 150 a minute."""

    def __init__(self) -> None:
        self.client = make_client()

    def get(self, params: dict) -> dict:
        for attempt in range(6):
            time.sleep(0.4)
            r = self.client.get(API, params={**params, "format": "json", "formatversion": 2})
            if r.status_code == 429 or r.status_code >= 500:
                wait = int(r.headers.get("Retry-After", 10 * (attempt + 1)))
                print(f"  HTTP {r.status_code}, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError("API kept failing")


def download_dump() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    if DUMP.exists():
        print(f"dump present ({DUMP.stat().st_size/1e6:.1f} MB)")
        return
    print("downloading dump ...")
    with make_client().stream("GET", DUMP_URL) as r:
        r.raise_for_status()
        with open(DUMP, "wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)


def fetch_categories(api: Api) -> dict[int, list[str]]:
    cache = DATA / "categories.json"
    if cache.exists():
        return {int(k): v for k, v in json.loads(cache.read_text()).items()}
    print("fetching category membership ...")
    params = dict(action="query", generator="categorymembers", gcmtitle="Category:Published",
                  gcmnamespace=0, gcmlimit=500, prop="categories", cllimit=500, clshow="!hidden")
    cats: dict[int, set[str]] = {}
    cont: dict = {}
    calls = 0
    while True:
        data = api.get({**params, **cont})
        calls += 1
        for p in data.get("query", {}).get("pages", []):
            s = cats.setdefault(p["pageid"], set())
            for c in p.get("categories", []):
                s.add(c["title"].removeprefix("Category:").strip())
        if calls % 25 == 0:
            print(f"  {calls} calls, {len(cats)} articles", flush=True)
        if "continue" not in data:
            break
        cont = data["continue"]
    out = {k: sorted(v) for k, v in cats.items()}
    cache.write_text(json.dumps(out))
    return out


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def plain(code) -> str:
    return re.sub(r"\s+", " ", mw.parse(str(code)).strip_code()).strip()


def tpl_name(t: Template) -> str:
    return re.sub(r"[_\s]+", " ", str(t.name).strip().lower())


def tpl_param(t: Template, key, default=""):
    return str(t.get(key).value).strip() if t.has(key) else default


class Ctx:
    def __init__(self) -> None:
        self.images: list[dict] = []


def parse_file_link(n: Wikilink, ctx: Ctx) -> str:
    filename = str(n.title).split(":", 1)[1].strip()
    parts: list[list] = [[]]
    if n.text is not None:
        for node in n.text.nodes:
            if isinstance(node, Text):
                pieces = str(node).split("|")
                parts[-1].append(pieces[0])
                for piece in pieces[1:]:
                    parts.append([piece])
            else:
                parts[-1].append(node)
    caption_code = None
    for part in parts:
        text = "".join(str(x) for x in part).strip()
        if not text or IMAGE_OPTIONS.match(text):
            continue
        caption_code = mw.parse("".join(str(x) for x in part))
    credit = None
    caption = ""
    if caption_code is not None:
        for t in caption_code.filter_templates(recursive=False):
            if tpl_name(t) in CREDIT_TEMPLATES:
                credit = plain(tpl_param(t, 1)) or credit
                caption_code.remove(t)
        caption = plain(caption_code)
    ctx.images.append({"file": filename, "caption": caption, "credit": credit})
    return f"\n\n@@IMG{len(ctx.images) - 1}@@\n\n"


def render_template(t: Template, ctx: Ctx) -> str:
    name = tpl_name(t)
    if name in ("w", "wikipedia", "wp"):
        label = tpl_param(t, 2) or tpl_param(t, 1)
        return esc(plain(label))
    if name in ("wikt", "wiktionary"):
        return esc(plain(tpl_param(t, 2) or tpl_param(t, 1)))
    if name in ("cquote", "quote", "quoteleft", "quotation", "translated quote"):
        text = render(mw.parse(tpl_param(t, 1)), ctx)
        text = re.sub(r"\s+", " ", text).strip()
        return f"\n\n<blockquote>{text}</blockquote>\n\n" if text else ""
    if name in ("wniq", "wnir"):
        who = plain(tpl_param(t, 1)) or WNI_EMPTY
        return f"\n\n<b>{esc(who)}:</b> "
    return ""  # date, publish, archived-*, topic and infobox templates, sources, etc.


def render(code, ctx: Ctx) -> str:
    out: list[str] = []
    for n in code.nodes:
        if isinstance(n, Text):
            out.append(esc(str(n)))
        elif isinstance(n, HTMLEntity):
            out.append(esc(n.normalize()))
        elif isinstance(n, Wikilink):
            title = str(n.title).strip()
            low = title.lower().lstrip(":")
            if low.startswith(("file:", "image:", "media:")) and not str(n.title).startswith(":"):
                out.append(parse_file_link(n, ctx))
                continue
            if low.startswith("category:"):
                continue
            prefix = low.split(":", 1)[0] if ":" in low else ""
            if prefix and re.fullmatch(r"[a-z]{2,3}(-[a-z]+)?", prefix) and prefix != "wp":
                continue  # interlanguage link
            target = title.split(":", 1)[-1] if prefix else title
            if n.text is not None and str(n.text).strip():
                out.append(render(n.text, ctx))
            elif n.text is not None:  # pipe trick: [[Foo (bar)|]]
                out.append(esc(re.sub(r"\s*\(.*?\)\s*$", "", target).strip()))
            else:
                out.append(esc(target))
        elif isinstance(n, ExternalLink):
            url = str(n.url).strip()
            label = render(n.title, ctx) if n.title is not None and str(n.title).strip() else esc(url)
            out.append(f'<a href="{html.escape(url)}">{label}</a>' if url.startswith(("http", "mailto")) else label)
        elif isinstance(n, Heading):
            lvl = min(max(n.level, 2), 4)
            text = render(n.title, ctx).strip()
            out.append(f"\n\n<h{lvl}>{text}</h{lvl}>\n\n")
        elif isinstance(n, Template):
            out.append(render_template(n, ctx))
        elif isinstance(n, Tag):
            tag = str(n.tag).strip().lower()
            inner = render(n.contents, ctx) if n.contents is not None else ""
            if tag in ("ref", "references", "gallery", "includeonly", "nowiki"):
                continue  # (noinclude content IS shown on the page itself, so it is rendered below)
            if tag == "br":
                out.append("\n")
            elif tag in ("b", "i") and n.wiki_markup:  # wiki bold and italics; a real HTML <b> is left as it was
                out.append(f"<{tag}>{inner}</{tag}>" if inner.strip() else inner)
            elif tag == "li" and n.wiki_markup in ("*", "#"):
                out.append(n.wiki_markup)  # the marker stays in the text; to_blocks turns those lines into <ul>/<ol>
            elif tag == "blockquote":
                out.append(f"\n\n<blockquote>{re.sub(r'\s+', ' ', inner).strip()}</blockquote>\n\n")
            elif tag in ("p", "div"):
                out.append(f"\n\n{inner}\n\n")
            else:
                out.append(inner)
        elif isinstance(n, Comment):
            continue
    return "".join(out)


def to_blocks(s: str) -> str:
    s = re.sub(r"'''(.+?)'''", r"<b>\1</b>", s)
    s = re.sub(r"''(.+?)''", r"<i>\1</i>", s)
    blocks: list[str] = []
    para: list[str] = []
    items: list[str] = []
    list_tag = "ul"

    def flush() -> None:
        nonlocal para, items
        if para:
            blocks.append("<p>" + " ".join(para) + "</p>")
            para = []
        if items:
            blocks.append(f"<{list_tag}>" + "".join(f"<li>{i}</li>" for i in items) + f"</{list_tag}>")
            items = []

    for line in s.split("\n"):
        t = line.strip()
        if not t or re.fullmatch(r"-{4,}|__\w+__", t):
            flush()
        elif t.startswith(("{|", "|}", "|-", "|", "!=")):
            continue  # wiki tables
        elif re.match(r"<h[2-4]>.*</h[2-4]>$", t) or t.startswith("<blockquote>") or t.startswith("@@IMG"):
            flush()
            blocks.append(t)
        elif t[0] in "*#":
            tag = "ol" if t[0] == "#" else "ul"
            if para or (items and tag != list_tag):  # a numbered list straight after a bullet list is a new list
                flush()
            list_tag = tag
            items.append(t.lstrip("*# ").strip())
        else:
            if items:
                flush()
            para.append(t.lstrip(":; "))
    flush()
    return "\n".join(blocks)


def parse_date(code) -> dt.datetime | None:
    for t in code.filter_templates():  # recursive: the date is often wrapped in <noinclude>
        if tpl_name(t) == "date":
            raw = plain(tpl_param(t, 1))
            for fmt in ("%B %d, %Y", "%d %B %Y", "%B %d %Y", "%Y-%m-%d"):
                try:
                    return dt.datetime.strptime(raw, fmt).replace(tzinfo=dt.timezone.utc)
                except ValueError:
                    pass
    return None


MAGIC_WORDS = re.compile(r"\{\{\s*(?:DISPLAYTITLE|DEFAULTSORT|NOTOC|NOEDITSECTION)[^}]*\}\}", re.I)
STRAY_MARKUP = re.compile(r"\{\{w\||\[\[|\]\]|\{\{|\}\}")


def convert(title: str, wikitext: str) -> dict | None:
    wikitext = MAGIC_WORDS.sub("", wikitext)
    full = mw.parse(wikitext)
    published_at = parse_date(full)
    is_pd = any(tpl_name(t) == "archived-pd" for t in full.filter_templates())
    m = END_MARKERS.search(wikitext)
    body_src, tail = (wikitext[: m.start()], wikitext[m.start():]) if m else (wikitext, "")
    ctx = Ctx()
    rendered = render(mw.parse(body_src), ctx)
    if "<math" not in body_src:  # typos like "[[UK]" in the source leave stray brackets behind
        rendered = STRAY_MARKUP.sub("", rendered)
    body = to_blocks(rendered)
    pubs = []
    for t in mw.parse(tail).filter_templates():
        if tpl_name(t) in ("source", "source-pr") and t.has("pub"):
            pub = plain(tpl_param(t, "pub"))
            if pub and pub not in pubs:
                pubs.append(pub)
    return {
        "title": title, "published_at": published_at, "body": body, "images": ctx.images,
        "license": "Public domain" if is_pd else "CC BY 2.5",
        "sources": pubs,
    }


def fetch_image_info(api: Api, files: list[str]) -> dict[str, dict]:
    cache = DATA / "images.json"
    info: dict[str, dict] = json.loads(cache.read_text()) if cache.exists() else {}
    todo = [f for f in files if f not in info]
    print(f"images: {len(files)} distinct, {len(todo)} to look up")
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = api.get({
            "action": "query", "prop": "imageinfo", "iiprop": "url|extmetadata",
            "iiextmetadatafilter": "Artist|Credit|LicenseShortName|Attribution",
            "titles": "|".join("File:" + b for b in batch),
        })
        q = data.get("query", {})
        back = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for p in q.get("pages", []):
            asked = back.get(p["title"], p["title"]).removeprefix("File:")
            ii = (p.get("imageinfo") or [None])[0]
            if ii:
                md = ii.get("extmetadata")
                md = md if isinstance(md, dict) else {}

                def val(k: str) -> str:
                    entry = md.get(k)
                    raw = html.unescape(entry.get("value", "") if isinstance(entry, dict) else "")
                    raw = raw if isinstance(raw, str) else ""
                    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", raw)).strip()

                info[asked] = {"url": ii["url"].split("?")[0], "artist": val("Artist") or val("Credit"),
                               "license": val("LicenseShortName")}
            else:
                info[asked] = None
        if (i // 50) % 20 == 0:
            print(f"  images {i}/{len(todo)}", flush=True)
            cache.write_text(json.dumps(info))
    cache.write_text(json.dumps(info))
    return info


def norm_file(name: str) -> str:
    name = name.replace("_", " ").strip()
    return name[:1].upper() + name[1:]


def assemble(conv: dict, info: dict[str, dict]) -> tuple[str, list[dict]]:
    body = conv["body"]
    images: list[dict] = []
    for idx, img in enumerate(conv["images"]):
        token = f"@@IMG{idx}@@"
        meta = info.get(norm_file(img["file"]))
        if not meta:
            body = body.replace(token, "")
            continue
        credit = img["credit"] or meta["artist"] or None
        caption = img["caption"] or None
        fig_caption = " ".join(x for x in (esc(caption or ""), f"<i>Photo: {esc(credit)}</i>" if credit else "") if x)
        alt = esc(re.sub(r'"', "'", (caption or img["file"])[:200]))
        fig = (f'<figure><img src="{html.escape(meta["url"])}" alt="{alt}">'
               + (f"<figcaption>{fig_caption}</figcaption>" if fig_caption else "") + "</figure>")
        body = re.sub(rf"(?:<p>)?{token}(?:</p>)?", lambda _m: fig, body)
        images.append({"url": meta["url"], "caption": caption, "credit": credit,
                       "license_note": meta["license"] or None})
    body = re.sub(r"@@IMG\d+@@", "", body)
    return body, images


def iter_pages(limit_ids: set[int] | None):
    with bz2.open(DUMP, "rb") as f:
        for _ev, el in ET.iterparse(f):
            if el.tag.endswith("}page"):
                if el.find("{*}ns").text == "0" and el.find("{*}redirect") is None:
                    pid = int(el.find("{*}id").text)
                    if limit_ids is None or pid in limit_ids:
                        t = el.find("{*}revision/{*}text")
                        yield pid, el.find("{*}title").text, (t.text or "") if t is not None else ""
                el.clear()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="only the first N kept articles (for testing)")
    ap.add_argument("--no-db", action="store_true", help="convert and print samples, write nothing")
    ap.add_argument("--title", action="append", help="only this exact article title (repeatable, for testing)")
    args = ap.parse_args()

    download_dump()
    api = Api()
    cats = fetch_categories(api)
    kept_ids = {pid for pid, c in cats.items() if not (set(c) & DROP_CATEGORIES)}
    print(f"published {len(cats)}, kept after category drop {len(kept_ids)}")

    converted: dict[int, dict] = {}
    skipped_short = 0
    for pid, title, text in iter_pages(kept_ids):
        if args.title and title not in args.title:
            continue
        conv = convert(title, text)
        if conv is None:
            continue
        words = len(re.sub(r"<[^>]+>|@@IMG\d+@@", " ", conv["body"]).split())
        if words < MIN_WORDS:
            skipped_short += 1
            continue
        conv["pid"] = pid
        converted[pid] = conv
        if args.limit and len(converted) >= args.limit:
            break
    print(f"converted {len(converted)}, skipped as too short (<{MIN_WORDS} words): {skipped_short}")

    files = sorted({norm_file(i["file"]) for c in converted.values() for i in c["images"]})
    info = fetch_image_info(api, files)

    rows = []
    for pid, conv in converted.items():
        body_html, images = assemble(conv, info)
        body_html = common.clean_html(body_html)
        text = common.html_to_text(body_html)
        cat_list = [c for c in cats[pid] if c not in STRUCTURAL and not DATE_CATEGORY.match(c)]
        if conv["published_at"] is None:  # no {{date}} template: use the dated category instead
            for c in cats[pid]:
                try:
                    conv["published_at"] = dt.datetime.strptime(c, "%B %d, %Y").replace(tzinfo=dt.timezone.utc)
                    break
                except ValueError:
                    pass
        url = "https://en.wikinews.org/wiki/" + urllib.parse.quote(conv["title"].replace(" ", "_"), safe="/:@!$&'()*+,;=-._~")
        rows.append(({
            "source": "wikinews", "source_id": str(pid), "url": url, "title": conv["title"],
            "author": None, "published_at": conv["published_at"], "language": "en",
            "categories": cat_list, "body_html": body_html, "body_text": text,
            "word_count": len(text.split()), "license": conv["license"],
            "repost_note": ("Sources: " + "; ".join(conv["sources"])) if conv["sources"] else None,
        }, images))

    if args.no_db:
        for art, imgs in rows[:3]:
            print("\n=====", art["title"], art["published_at"], art["license"], art["categories"][:6])
            print(art["body_html"][:1800])
            print("images:", imgs[:2])
            print("repost_note:", art["repost_note"])
        return

    with common.connect() as conn:
        with conn.cursor() as cur:
            for n, (art, imgs) in enumerate(rows, 1):
                common.save_article(cur, art, imgs)
                if n % 1000 == 0:
                    conn.commit()
                    print(f"  saved {n}/{len(rows)}", flush=True)
        conn.commit()
    print(f"done: {len(rows)} Wikinews articles saved")


if __name__ == "__main__":
    main()
