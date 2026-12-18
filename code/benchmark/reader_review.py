"""Build a private editorial review from existing benchmark results. No API calls."""
import argparse
import base64
import hashlib
import json
import random
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from selectolax.lexbor import LexborHTMLParser

CODE = Path(__file__).resolve().parents[1]
DATA = CODE.parent / "data"
BASE = DATA / "benchmark"
OUT = BASE / "reader-review"
SPECIAL = {"I think museums should always be free.": "3700",
           "My cat has a better social life than me": "13010",
           "A four-day week would get more work done here.": "5595"}


def article(aid, grade):
    path = DATA / "export/articles" / f"{int(aid)}.json"
    if not path.exists():  # articles that left the live index are kept for the benchmark
        path = DATA / "benchmark/pool/articles" / path.name
    raw = json.loads(path.read_text())
    html = re.sub(r"</?(?:p|li|h[1-6]|br|div|blockquote)\b[^>]*>", "\n", raw["bodyHtml"], flags=re.I)
    tree = LexborHTMLParser(html)
    for node in tree.css("figure, script, style, table"):
        node.decompose()
    text = tree.body.text().replace("<noinclude>", "")
    paragraphs = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    if not paragraphs or not raw["url"].startswith(("https://", "http://")):
        raise ValueError(f"Incomplete article {aid}")
    return dict(id=aid, title=raw["title"], url=raw["url"], source=raw["source"],
                author=raw["author"], date=(raw["publishedAt"] or "")[:10],
                license=raw["license"], note=raw.get("repostNote"), paragraphs=paragraphs,
                grades={j: grade[j] for j in ("jev", "deepseek")} if grade else None)


def select(groups, grades, picks):
    rng = random.Random(190)
    cases = []
    for category, texts in groups.items():
        remaining = list(texts)
        rng.shuffle(remaining)

        def add(q, kind, a, b):
            if a == b:
                raise ValueError("A comparison needs distinct articles")
            remaining.remove(q)
            cases.append(dict(comment=q, category=category, kind=kind, ids=[a, b]))

        for q in texts:
            if q in SPECIAL:
                add(q, "archive", picks[q]["first"], SPECIAL[q])
        for q in remaining:
            rows = list(grades[q].values())
            left = [r for r in rows if r["jev"] >= 3 > r["deepseek"]]
            right = [r for r in rows if r["deepseek"] >= 3 > r["jev"]]
            if left and right:
                add(q, "judges", max(left, key=lambda r: r["jev"])["id"],
                    max(right, key=lambda r: (r["deepseek"], -r["jev"]))["id"])
                break
        else:
            raise ValueError(f"No disagreement in {category}")
        q = next(q for q in remaining if picks[q]["first"] != picks[q]["learned"])
        add(q, "pickers", picks[q]["first"], picks[q]["learned"])
        if len(remaining) == len(texts)-2:
            # Compare the first pick with the strongest alternative in the judged pool.
            def alternative(q):
                return max((r for aid, r in grades[q].items() if aid != picks[q]["first"]),
                           key=lambda r: (min(r["jev"], r["deepseek"]), r["jev"]+r["deepseek"]))
            q = max(remaining, key=lambda q: min(alternative(q)[j] for j in ("jev", "deepseek")))
            add(q, "alternative", picks[q]["first"], alternative(q)["id"])
    rng.shuffle(cases)
    for kind in sorted({c["kind"] for c in cases}):
        subset = [c for c in cases if c["kind"] == kind]
        for c in rng.sample(subset, len(subset)//2):
            c["ids"].reverse()
    return cases


def build():
    groups = json.loads(Path(__file__).with_name("remarks.json").read_text())
    grades = {q: {} for texts in groups.values() for q in texts}
    for row in json.loads((BASE / "remarks/results.json").read_text()):
        grades[row["comment"]][row["id"]] = row
    picks = {r["comment"]: {k: next(iter(r["probabilities"][k])) for k in ("first", "learned")}
             for r in json.loads((BASE / "learned/results.json").read_text())}
    cases = select(groups, grades, picks)
    for c in cases:
        q = c["comment"]
        c["articles"] = [article(k, grades[q].get(k)) for k in c.pop("ids")]
        c["picks"] = picks[q]
    return cases


def render(cases, version):
    fonts = []
    for name, suffix in [("unifrakturmaguntia", "400"), ("newsreader", "wght"), ("fraunces", "wght")]:
        pkg = "@fontsource" if suffix == "400" else "@fontsource-variable"
        path = CODE / f"web/node_modules/{pkg}/{name}/files/{name}-latin-{suffix}-normal.woff2"
        if path.exists():
            data = base64.b64encode(path.read_bytes()).decode()
            fonts.append(f"@font-face{{font-family:{name};font-weight:100 900;src:url(data:font/woff2;base64,{data})}}")
    template = Path(__file__).with_name("reader_review.html").read_text()
    return (template.replace("/*fonts*/", "".join(fonts)).replace("__VERSION__", version)
            .replace("__CASES__", json.dumps(cases, ensure_ascii=False).replace("<", r"\u003c")))


def snapshot(cases, version, answers):
    if (not isinstance(answers, list) or len(answers) != len(cases)
            or any(a not in (None, "A", "B", "neither") for a in answers)):
        raise ValueError("Invalid answers")
    return dict(version=version, answers=answers, reviews=[
        dict(comment=c["comment"], category=c["category"], kind=c["kind"], choice=a,
             articles=[x["id"] for x in c["articles"]],
             selected=c["articles"]["AB".index(a)]["id"] if a in ("A", "B") else None)
        for c, a in zip(cases, answers, strict=True)])


def serve(cases, version, html, port):
    path = OUT / f"votes-{version}.json"
    host = f"127.0.0.1:{port}"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, value, mime="application/json"):
            data = value.encode() if mime == "text/html" else json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", mime+"; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") != host:
                return self.send_error(403)
            if self.path == "/":
                return self.reply(html, "text/html")
            if self.path == "/votes":
                return self.reply(json.loads(path.read_text()) if path.exists() else
                                  snapshot(cases, version, [None]*len(cases)))
            self.send_error(404)

        def do_POST(self):
            if (self.path != "/votes" or self.headers.get("Host") != host or
                    self.headers.get("Origin") != "http://"+host or
                    self.headers.get_content_type() != "application/json"):
                return self.send_error(403)
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 4096:
                    raise ValueError
                payload = json.loads(self.rfile.read(size))
                if payload["version"] != version:
                    return self.send_error(409)
                data = snapshot(cases, version, payload["answers"])
            except (KeyError, TypeError, ValueError):
                return self.send_error(400)
            current = json.loads(path.read_text())["answers"] if path.exists() else [None]*len(cases)
            if current != payload.get("previous") and current != data["answers"]:
                return self.send_error(409)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
            tmp.replace(path)
            self.reply({"saved": True})

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print("http://"+host, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8741)
    args = parser.parse_args()
    cases = build()
    version = hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()[:16]
    html = render(cases, version)
    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(html)
    print(OUT / "index.html", version, flush=True)
    if args.serve:
        serve(cases, version, html, args.port)
