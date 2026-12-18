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

Optional judge (JUDGE=true plus the TYPESAFE_API_KEY secret): the candidates are re-ranked by TypeSafe's Jev, which sees the
comment, so the comment leaves Cloudflare for api.typesafe.ai. Off by default. Without it the comment goes nowhere but Workers AI.

Usage numbers go to a Workers Analytics Engine dataset (binding ANALYTICS): counts, outcomes, scores and article
ids, never any text the reader wrote. See record() and docs/analytics.md.
"""
import asyncio
import json
import random
from urllib.parse import urlparse

from js import Object
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint, fetch

# Optional judge (setting JUDGE, off by default): TypeSafe's Jev reads the comment beside the opening of each candidate and the
# Worker shows the one whose average answer is highest: two questions about the subject and three about whether the article
# reads as a reply to the comment. The comment is sent to api.typesafe.ai when it is on.
# The questions must stay identical to benchmark/judge_variants.py LIVE_QUESTIONS (a test checks it).
JUDGE_URL = "https://api.typesafe.ai/v1/systemone"
JUDGE_MODEL = "jev-1.14.0"
JUDGE_QUESTIONS = {
    "main_subject": {
        "type": "noul",
        "instructions": "Is the main subject of `comment` also the main subject of `article`?",
        "criteria": {"true": "`article` is mainly about the same person, thing or situation that `comment` talks about.",
                     "false": "`article` mentions it only in passing, or is mainly about something else."}},
    "bears_on": {
        "type": "noul",
        "instructions": "Do the events in `article` bear directly on what `comment` says?",
        "criteria": {"true": "`article` gives an example of, a reason for, or a counterexample to the claim, feeling or situation in `comment`.",
                     "false": "The events in `article` are unrelated to what `comment` says, even where the subject is similar."}},
    "fitting_reply": {
        "type": "noul",
        "instructions": "Would the writer of `comment` feel that `article` is a fitting reply to what they said?",
        "criteria": {"true": "The events in `article` illustrate, support, challenge or play on the point, feeling or joke in `comment`.",
                     "false": "`article` only shares a subject, a word or a general mood with `comment`, or needs an explanation to connect to it."}},
    "more_than_topic": {
        "type": "noul",
        "instructions": "Is `article` connected to `comment` by more than a shared topic?",
        "criteria": {"true": "Specific events or claims in `article` respond to the point the writer of `comment` makes.",
                     "false": "`article` and `comment` are only about the same subject."}},
    "shows_the_point": {
        "type": "noul",
        "instructions": "Do the events in `article` show the thing `comment` is pointing at?",
        "criteria": {"true": "`article` gives an example, a cause or a counterexample of what `comment` says or feels.",
                     "false": "`article` does not show what `comment` is pointing at."}},
}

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


NO_NUMBER = -1  # an Analytics Engine number that does not apply to this event (real scores are never negative)


class Default(WorkerEntrypoint):
    def record(self, event, outcome, detail="", article_id="", best=NO_NUMBER, candidates=NO_NUMBER, seen=NO_NUMBER):
        """Write one usage data point to Analytics Engine. It can never fail a request, and it never takes text.

        Columns: blob1 event, blob2 outcome, blob3 detail (how an article was reached, or an error type), blob4 article
        id; double1 best match score, double2 candidates considered, double3 how many stories the reader has seen.
        Only fixed words, numbers and article ids go in. The comment, and anything derived from its words, never does.
        """
        try:
            binding = getattr(self.env, "ANALYTICS", None)
            if binding is not None:
                binding.writeDataPoint(js({
                    "indexes": [event],
                    "blobs": [event, outcome, str(detail), str(article_id)],
                    "doubles": [float(best), float(candidates), float(seen)],
                }))
        except Exception:
            pass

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

    async def article_response(self, article_id, via="id"):
        """`via` is how the reader got here: match, id, random or well-known (it only labels the usage data)."""
        text = await self.article_text(article_id)
        if text is None:
            self.record("article", "not_found", via, article_id)
            return error("not_found", 404)
        self.record("article", "ok", via, article_id)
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

    def judge_on(self):
        on = str(getattr(self.env, "JUDGE", "false")).strip().lower() in ("1", "true", "yes", "on")
        return on and bool(getattr(self.env, "TYPESAFE_API_KEY", None))

    async def judge_one(self, comment, meta):
        """How well one candidate answers the comment, 0 to 1: the average of the five questions' answers."""
        state = {"comment": comment, "article": {"title": meta.get("title", ""), "opening": meta.get("opening", "")}}
        resp = await fetch(JUDGE_URL, method="POST",
                           headers={"content-type": "application/json", "authorization": f"Bearer {self.env.TYPESAFE_API_KEY}"},
                           body=json.dumps({"state": state, "model": JUDGE_MODEL, "questions": JUDGE_QUESTIONS}))
        if int(resp.status) != 200:
            raise RuntimeError("judge_status")
        answers = py(await resp.json())["answers"]
        return sum(answers[k]["noul"] for k in JUDGE_QUESTIONS) / len(JUDGE_QUESTIONS)

    async def judge_pick(self, comment, matches, seen):
        """(candidate, its judge average) for the candidate the judge likes best, or (None, None).

        Every candidate is judged, seen ones too. The best unseen candidate at or above JUDGE_MIN wins; if there is none
        (the reader has used up the good ones, for example by trying the same comment again) the best seen one at or above
        JUDGE_MIN is repeated, but not the article shown last. If nothing reaches JUDGE_MIN the best one is returned with its
        low score and the caller says no match. (None, None) means nothing to judge or every call failed (judge errors and slow
        answers drop that candidate); the caller then falls back to the cosine pick and the cosine cutoff.
        """
        cands = [m for m in matches if (m.get("metadata") or {}).get("opening")]
        if not cands:
            return None, None
        timeout = self.setting("JUDGE_TIMEOUT", "3")
        floor = self.setting("JUDGE_MIN", "0.2")

        async def score(m):
            try:
                return await asyncio.wait_for(self.judge_one(comment, m["metadata"]), timeout)
            except Exception:
                return None

        scores = await asyncio.gather(*[score(m) for m in cands])
        judged = [(s, m["score"], i) for i, (s, m) in enumerate(zip(scores, cands)) if s is not None]
        if not judged:
            return None, None
        is_seen = lambda x: int(cands[x[2]]["id"]) in seen
        fresh = [x for x in judged if not is_seen(x) and x[0] >= floor]
        if fresh:
            top = max(fresh)
        else:
            last = seen[-1] if seen else None
            repeats = [x for x in judged if is_seen(x) and x[0] >= floor]
            repeats = [x for x in repeats if int(cands[x[2]]["id"]) != last] or repeats
            top = max(repeats) if repeats else max(judged)
        return cands[top[2]], top[0]

    async def match(self, request):
        try:
            body = py(await request.json()) or {}
            comment = str(body.get("comment", "")).strip()[:MAX_COMMENT_CHARS]
            # Ids the reader has already been shown, oldest first (kept in their own browser, never stored here).
            seen = [int(i) for i in (body.get("seen") or [])[-MAX_SEEN:]]
        except Exception:
            self.record("match", "bad_request")
            return error("bad_request", 400)
        if not comment:
            self.record("match", "bad_request")
            return error("bad_request", 400)
        vector = await self.embed(comment)
        pool_size = int(self.setting("MATCH_POOL", "8"))
        judging = self.judge_on()
        opts = {"topK": pool_size, **({"returnMetadata": "all"} if judging else {})}
        res = py(await self.env.VECTORS.query(js(vector), js(opts)))
        matches = res.get("matches") or []
        if not matches:
            self.record("match", "no_match", seen=len(seen))
            return error("no_match", 404)
        best = matches[0]["score"]
        wide = best - self.setting("MATCH_WIDE_MARGIN", "0.15")
        matches = [m for m in matches if m["score"] >= wide]
        picked, how = None, ""
        if judging:
            # With the judge on, match / no match is decided by the judge's own average, not by the cosine: the cosine of a
            # short reaction ("thats boring") is no different from that of gibberish, but the judge tells them apart.
            picked, judge_score = await self.judge_pick(comment, matches, seen)
            if picked is not None and judge_score < self.setting("JUDGE_MIN", "0.2"):
                self.record("match", "no_match", "judge_low", best=best, candidates=len(matches), seen=len(seen))
                return error("no_match", 404)
            how = "judged" if picked else "judge_fallback"
        if picked is None:
            # The cutoff only decides match / no match, using the best score. The alternatives are then judged
            # against the best (Vectorize scores are compressed, so an absolute cutoff would drop them all).
            if best < self.setting("MATCH_THRESHOLD", "0.40"):
                self.record("match", "no_match", best=best, seen=len(seen))
                return error("no_match", 404)
            picked = self.choose(matches, seen)
        chosen = picked["id"]
        self.record("match", "matched", how, chosen, best=best, candidates=len(matches), seen=len(seen))
        return await self.article_response(chosen, via="match")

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
                return await self.article_response(rid, via="random") if rid else error("no_match", 404)
            if path == "/api/articles/well-known" and method == "GET":
                rid = await self.well_known_id()
                return await self.article_response(rid, via="well-known") if rid else error("no_match", 404)
            if path.startswith("/api/articles/") and method == "GET":
                tail = path.rsplit("/", 1)[1]
                return await self.article_response(tail) if tail.isdigit() else error("not_found", 404)
            return error("not_found", 404)
        except Exception as e:  # never echo request content; the type name is enough to debug
            self.record("error", "server_error", type(e).__name__)
            return json_response({"error": "server_error", "type": type(e).__name__}, 503)
