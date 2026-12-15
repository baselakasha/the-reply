"""The Reply, on Cloudflare. One Python Worker: the API under /api/*; the React build is served as static assets.

Routes
  GET  /api/config                 -> {"gentleOnly": bool}
  POST /api/match  {"comment": "", "seen": [ids]} -> an article that fits the comment (random among the best,
                                   skipping seen ones), or 404 {"error": "no_match"}
  GET  /api/articles/random        -> a random article
  GET  /api/articles/well-known    -> a well-known article (falls back to random until meta/wellknown.json exists)
  GET  /api/articles/{id}          -> one article

Every article response carries rail.nearby: the 3 articles closest in meaning. The reader's comment is only
embedded, then dropped: it is never logged, stored or put in a URL. Everything stored is already "gentle" (light),
so GENTLE_ONLY only decides whether the UI offers a switch.
"""
import json
import random
from urllib.parse import urlparse

from js import Object
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint

MODEL = "@cf/baai/bge-small-en-v1.5"
POOLING = "cls"  # must match how the stored vectors were made (embed/workers_ai.py)
NEARBY = 3
MAX_COMMENT_CHARS = 1000
MAX_SEEN = 100  # most recent seen ids the browser may send
MAX_ID = 30000  # a bit above the largest article id, for random picks


def js(value):
    """Python dict/list -> JavaScript object, which is what the bindings expect."""
    return to_js(value, dict_converter=Object.fromEntries)


def py(value):
    """JavaScript proxy -> Python; values that are already Python pass through."""
    return value.to_py() if hasattr(value, "to_py") else value


def json_response(data, status=200):
    return Response(json.dumps(data), status=status,
                    headers={"content-type": "application/json", "cache-control": "no-store"})


def error(code, status):
    return json_response({"error": code}, status)


class Default(WorkerEntrypoint):
    # ---- helpers ---------------------------------------------------------------------------------

    async def embed(self, text):
        out = await self.env.AI.run(MODEL, js({"text": [text], "pooling": POOLING}))
        return py(out)["data"][0]

    async def article_text(self, article_id):
        """The stored article JSON as text (not parsed: parsing a long article costs CPU)."""
        obj = await self.env.ARTICLES.get(f"articles/{int(article_id)}.json")
        return await obj.text() if obj else None

    async def nearby(self, article_id):
        """The articles closest in meaning to this one, as small summaries for the side rail."""
        try:
            res = await self.env.VECTORS.queryById(str(article_id), js({"topK": NEARBY + 1, "returnMetadata": "all"}))
            items = []
            for m in py(res)["matches"]:
                if m["id"] == str(article_id):
                    continue
                meta = m.get("metadata") or {}
                year = meta.get("year")
                items.append({
                    "id": int(m["id"]),
                    "source": meta.get("source", ""),
                    "title": meta.get("title", ""),
                    "publishedAt": f"{int(year)}-01-01" if year else None,
                })
            return items[:NEARBY]
        except Exception:
            return []  # the side rail is optional: never fail the whole page for it

    async def article_response(self, article_id):
        text = await self.article_text(article_id)
        if text is None:
            return error("not_found", 404)
        rail = json.dumps({"nearby": await self.nearby(article_id)})
        # The stored JSON is one object with no "rail" key, so splice the rail in without parsing it.
        body = text[:-1] + ',"rail":' + rail + "}"
        return Response(body, headers={"content-type": "application/json", "cache-control": "no-store"})

    async def random_id(self, key_prefix="articles/"):
        """A random stored article id: list one key after a random starting point (wraps to the first)."""
        start = f"{key_prefix}{random.randint(1, MAX_ID)}"
        for opts in ({"prefix": key_prefix, "startAfter": start, "limit": 1}, {"prefix": key_prefix, "limit": 1}):
            listing = await self.env.ARTICLES.list(js(opts))  # a JS object: read it by attribute
            if len(listing.objects) > 0:
                key = str(listing.objects[0].key)
                return int(key.rsplit("/", 1)[1].split(".")[0])
        return None

    async def well_known_id(self):
        obj = await self.env.ARTICLES.get("meta/wellknown.json")
        if obj:
            ids = json.loads(await obj.text())
            if ids:
                return random.choice(ids)
        return await self.random_id()

    # ---- routes ----------------------------------------------------------------------------------

    def setting(self, name, default):
        return float(getattr(self.env, name, default))

    def choose(self, matches, seen):
        """Pick one match: random but weighted to the best, and not one the reader has already seen.

        Tiers, in order: (1) unseen matches scoring within MATCH_MARGIN of the best; (2) any other unseen
        match (the pool is the top MATCH_POOL within MATCH_WIDE_MARGIN of the best); (3) everything in the
        pool has been seen, so show them again, but not the one shown last. `matches` is sorted best first.
        """
        best = matches[0]["score"]
        floor = best - self.setting("MATCH_MARGIN", "0.05")
        near = [m for m in matches if m["score"] >= floor]
        unseen = lambda ms: [m for m in ms if int(m["id"]) not in seen]
        pool = unseen(near) or unseen(matches)
        if not pool:
            last = seen[-1] if seen else None
            pool = [m for m in matches if int(m["id"]) != last] or matches
        # Weights favour higher scores; the small constant keeps weak-but-eligible picks possible.
        weights = [(m["score"] - floor if m["score"] > floor else 0.0) + 0.02 for m in pool]
        return random.choices(pool, weights=weights, k=1)[0]

    async def match(self, request):
        try:
            body = py(await request.json()) or {}
            comment = str(body.get("comment", "")).strip()[:MAX_COMMENT_CHARS]
            # Ids the reader has already been shown, oldest first (kept in their own browser, never stored here).
            seen = [int(i) for i in (body.get("seen") or [])[-MAX_SEEN:]]
        except Exception:
            return error("bad_request", 400)
        if not comment:
            return error("bad_request", 400)
        vector = await self.embed(comment)
        pool_size = int(self.setting("MATCH_POOL", "8"))
        res = py(await self.env.VECTORS.query(js(vector), js({"topK": pool_size})))
        matches = res.get("matches") or []
        # The cutoff only decides match / no match, using the best score. The alternatives are then judged
        # against the best (Vectorize scores are compressed, so an absolute cutoff would drop them all).
        if not matches or matches[0]["score"] < self.setting("MATCH_THRESHOLD", "0.40"):
            return error("no_match", 404)
        wide = matches[0]["score"] - self.setting("MATCH_WIDE_MARGIN", "0.15")
        matches = [m for m in matches if m["score"] >= wide]
        return await self.article_response(self.choose(matches, seen)["id"])

    async def fetch(self, request):
        path = urlparse(request.url).path.rstrip("/")
        method = request.method
        try:
            if path == "/api/config" and method == "GET":
                gentle = str(getattr(self.env, "GENTLE_ONLY", "true")).strip().lower() not in ("0", "false", "no", "off")
                return json_response({"gentleOnly": gentle})
            if path == "/api/match" and method == "POST":
                return await self.match(request)
            if path == "/api/articles/random" and method == "GET":
                rid = await self.random_id()
                return await self.article_response(rid) if rid else error("no_match", 404)
            if path == "/api/articles/well-known" and method == "GET":
                rid = await self.well_known_id()
                return await self.article_response(rid) if rid else error("no_match", 404)
            if path.startswith("/api/articles/") and method == "GET":
                tail = path.rsplit("/", 1)[1]
                return await self.article_response(tail) if tail.isdigit() else error("not_found", 404)
            return error("not_found", 404)
        except Exception as e:  # never echo request content; the type name is enough to debug
            return json_response({"error": "server_error", "type": type(e).__name__}, 503)
