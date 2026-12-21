#!/usr/bin/env python3
"""Save The Conversation's Atom feeds and report how much they hold. Run it yourself:

    python3 scripts/fetch_conversation.py                  download the feeds in FEEDS, then report
    python3 scripts/fetch_conversation.py file.atom ...    report on files you already saved (no network)

Downloads go to data/conversation/ with the date in the name, so nothing is overwritten and a later run adds to what
you have. It only reads the feeds: no article pages, no crawling, and nothing goes into the database.
Standard library only.
"""
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

SITE = "https://theconversation.com"
AGENT = "the-reply-feed-reader/0.1"
# Path before /articles.atom. Add or remove lines to taste; an address that does not exist is reported and skipped.
FEEDS = [
    "uk", "us", "europe",
    "uk/arts", "au/arts", "ca/culture", "au/books", "au/health", "au/environment",
    "africa/arts", "africa/health", "africa/environment", "africa/education", "africa/technology",
    "au/education", "au/technology", "ca/arts", "ca/education",
]
DATA = Path(__file__).resolve().parent.parent / "data" / "conversation"
NS = {"a": "http://www.w3.org/2005/Atom"}


def download() -> list[Path]:
    robots = urllib.robotparser.RobotFileParser()
    request = urllib.request.Request(f"{SITE}/robots.txt", headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        robots.parse(response.read().decode("utf-8", "replace").splitlines())
    DATA.mkdir(parents=True, exist_ok=True)
    for feed in FEEDS:
        url = f"{SITE}/{feed}/articles.atom"
        if not robots.can_fetch(AGENT, url):
            print(f"{feed}: robots.txt does not allow it, skipped")
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=60) as r:
                body = r.read()
            ET.fromstring(body)
        except (urllib.error.URLError, TimeoutError, ET.ParseError) as error:
            print(f"{feed}: failed ({error})")
        else:
            (DATA / f"{date.today()}-{feed.replace('/', '-')}.atom").write_bytes(body)
            print(f"{feed}: saved")
        time.sleep(5)  # one request every few seconds is plenty
    return sorted(DATA.glob("*.atom"))


def report(paths: list[Path]) -> None:
    seen: dict[str, str] = {}  # article id -> publish date
    print(f"\n{'file':<40}{'articles':>9}{'new':>6}  dates")
    for path in paths:
        entries = ET.parse(path).getroot().findall("a:entry", NS)
        dates = sorted(e.findtext("a:published", "", NS)[:10] for e in entries)
        new = 0
        for entry in entries:
            key = entry.findtext("a:id", "", NS)
            new += key not in seen
            seen[key] = entry.findtext("a:published", "", NS)[:10]
        span = f"{dates[0]} to {dates[-1]}" if dates else "empty"
        print(f"{path.name:<40}{len(entries):>9}{new:>6}  {span}")
    if seen:
        months: dict[str, int] = {}
        for day in seen.values():
            months[day[:7]] = months.get(day[:7], 0) + 1
        print(f"\n{len(seen)} different articles. By month: " + ", ".join(f"{m}: {n}" for m, n in sorted(months.items())))


if __name__ == "__main__":
    report([Path(p) for p in sys.argv[1:]] or download())
