"""The Reply, on AWS. One Lambda behind a function URL: the API under /api/*; CloudFront serves the React build from S3.

The same routes and behaviour as the Cloudflare Worker (worker/src/entry.py), which stays live until the cutover.

  GET  /api/config                 -> {"gentleOnly": bool}
  POST /api/match  {"comment": "", "seen": [ids]} -> an article that fits the comment, or 404 {"error": "no_match"}
  GET  /api/articles/random        -> a random article
  GET  /api/articles/well-known    -> a well-known article (random until meta/wellknown.json exists)
  GET  /api/articles/{id}          -> one article

Every article response carries rail.nearby: the 3 articles closest in meaning. The reader's comment is only embedded
(Amazon Titan Text Embeddings V2 on Bedrock, in this account and region), then dropped: it is never logged, stored or
put in a URL. Search is a matrix product over vectors shipped with the function (data/vectors.npy), so there is no
vector database. Articles live in an S3 bucket.

Optional judge (JUDGE=true plus a TypeSafe key): the candidates are re-ranked by TypeSafe's Jev, which sees the comment,
so the comment leaves AWS for api.typesafe.ai. See docs/benchmark.md.

Usage numbers go to the logs as one JSON line each (see record()): counts, outcomes, scores and article ids, never any
text the reader wrote. Query them with CloudWatch Logs Insights.
"""
import base64
import hmac
import json
import os
import random
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

# The judge questions must stay identical to the Worker's and to benchmark/judge_variants.py LIVE_QUESTIONS (a test checks it).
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

EMBED_MODEL = "amazon.titan-embed-text-v2:0"
EMBED_DIMENSIONS = 512  # must match how the stored vectors were made (embed/bedrock.py)
NEARBY = 3
MAX_COMMENT_CHARS = 1000
MAX_SEEN = 100  # most recent seen ids the browser may send
MAX_ID = 30000  # a bit above the largest article id, for random picks
NO_NUMBER = -1  # a usage number that does not apply to this event (real scores are never negative)

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data"))


class Index:
    """All vectors in memory. Rows are unit length, so a dot product is the cosine similarity."""

    def __init__(self, vectors, ids, meta):
        self.vectors = np.asarray(vectors, dtype=np.float32)
        self.ids = [int(i) for i in ids]
        self.meta = meta
        self.row = {article_id: i for i, article_id in enumerate(self.ids)}

    @classmethod
    def load(cls, directory=DATA_DIR):
        directory = Path(directory)
        return cls(np.load(directory / "vectors.npy"), json.loads((directory / "ids.json").read_text()),
                   json.loads((directory / "meta.json").read_text()))

    def top(self, scores, k):
        k = min(k, len(scores))
        part = np.argpartition(-scores, k - 1)[:k]
        return part[np.argsort(-scores[part])]

    def query(self, vector, k):
        """The k closest articles: [{"id": "123", "score": 0.61, "metadata": {...}}], best first."""
        scores = self.vectors @ np.asarray(vector, dtype=np.float32)
        return [{"id": str(self.ids[i]), "score": float(scores[i]), "metadata": self.meta[i]} for i in self.top(scores, k)]

    def nearby(self, article_id, k):
        """The k articles closest in meaning to this one (never itself); [] if it has no vector."""
        row = self.row.get(int(article_id))
        if row is None:
            return []
        scores = self.vectors @ self.vectors[row]
        scores[row] = -np.inf
        return [{"id": str(self.ids[i]), "score": float(scores[i]), "metadata": self.meta[i]}
                for i in self.top(scores, k) if scores[i] > -np.inf]


def response(data, status=200):
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": data if isinstance(data, str) else json.dumps(data)}


def error(code, status):
    return response({"error": code}, status)


def bedrock_embedder(client):
    def embed(text):
        body = json.dumps({"inputText": text, "dimensions": EMBED_DIMENSIONS, "normalize": True})
        out = client.invoke_model(modelId=EMBED_MODEL, body=body, contentType="application/json", accept="application/json")
        return json.loads(out["body"].read())["embedding"]
    return embed


def s3_store(client, bucket):
    class Store:
        def get_text(self, key):
            try:
                return client.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8")
            except client.exceptions.NoSuchKey:
                return None

        def first_key_after(self, prefix, start):
            """The first key under `prefix` after `start` (None if there is none)."""
            kwargs = {"Bucket": bucket, "Prefix": prefix, "MaxKeys": 1}
            if start:
                kwargs["StartAfter"] = start
            found = client.list_objects_v2(**kwargs).get("Contents") or []
            return found[0]["Key"] if found else None
    return Store()


def post_json(url, headers, body, timeout):
    """(status, parsed JSON) of a POST. Raises on network errors and timeouts."""
    req = urllib.request.Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


class Reply:
    def __init__(self, index, embed, store, env=None, post=post_json, log=print):
        self.index, self.embed, self.store, self.env, self.post, self.log = index, embed, store, env if env is not None else os.environ, post, log

    # ----- settings and usage data

    def setting(self, name, default):
        return float(self.env.get(name, default))

    def record(self, event, outcome, detail="", article_id="", best=NO_NUMBER, candidates=NO_NUMBER, seen=NO_NUMBER):
        """Write one usage data point to the logs. It can never fail a request, and it never takes text.

        Fields: event, outcome, detail (how an article was reached, or an error type), article id; best match score,
        candidates considered, how many stories the reader has seen. Only fixed words, numbers and article ids go in.
        The comment, and anything derived from its words, never does.
        """
        try:
            self.log(json.dumps({"usage": {"event": event, "outcome": outcome, "detail": str(detail), "article": str(article_id),
                                           "best": float(best), "candidates": float(candidates), "seen": float(seen)}}))
        except Exception:
            pass

    # ----- articles

    def nearby(self, article_id):
        """The articles closest in meaning to this one, as small summaries for the side rail."""
        try:
            items = []
            for m in self.index.nearby(article_id, NEARBY):
                meta = m["metadata"]
                year = meta.get("year")
                items.append({"id": int(m["id"]), "source": meta.get("source", ""), "title": meta.get("title", ""),
                              "publishedAt": f"{int(year)}-01-01" if year else None})
            return items
        except Exception:
            return []  # the side rail is optional: never fail the whole page for it

    def article_response(self, article_id, via="id"):
        """`via` is how the reader got here: match, id, random or well-known (it only labels the usage data)."""
        text = self.store.get_text(f"articles/{int(article_id)}.json")
        if text is None:
            self.record("article", "not_found", via, article_id)
            return error("not_found", 404)
        self.record("article", "ok", via, article_id)
        rail = json.dumps({"nearby": self.nearby(article_id)})
        # The stored JSON is one object with no "rail" key, so splice the rail in without parsing it.
        return response(text[:-1] + ',"rail":' + rail + "}")

    def random_id(self, key_prefix="articles/"):
        """A random stored article id: the first key after a random starting point (wraps to the first)."""
        for start in (f"{key_prefix}{random.randint(1, MAX_ID)}", None):
            key = self.store.first_key_after(key_prefix, start)
            if key:
                return int(key.rsplit("/", 1)[1].split(".")[0])
        return None

    def well_known_id(self):
        text = self.store.get_text("meta/wellknown.json")
        if text:
            ids = json.loads(text)
            if ids:
                return random.choice(ids)
        return self.random_id()

    # ----- choosing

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

    # ----- the optional judge

    def judge_on(self):
        on = str(self.env.get("JUDGE", "false")).strip().lower() in ("1", "true", "yes", "on")
        return on and bool(self.env.get("TYPESAFE_API_KEY"))

    def judge_one(self, comment, meta, timeout):
        """How well one candidate answers the comment, 0 to 1: the average of the five questions' answers."""
        state = {"comment": comment, "article": {"title": meta.get("title", ""), "opening": meta.get("opening", "")}}
        status, data = self.post(JUDGE_URL,
                                 {"content-type": "application/json", "authorization": f"Bearer {self.env['TYPESAFE_API_KEY']}"},
                                 json.dumps({"state": state, "model": JUDGE_MODEL, "questions": JUDGE_QUESTIONS}), timeout)
        if int(status) != 200:
            raise RuntimeError("judge_status")
        return sum(data["answers"][k]["noul"] for k in JUDGE_QUESTIONS) / len(JUDGE_QUESTIONS)

    def judge_pick(self, comment, matches, seen):
        """(candidate, its judge average) for the candidate the judge likes best, or (None, None).

        Every candidate is judged, seen ones too. The best unseen candidate at or above JUDGE_MIN wins; if there is none
        (the reader has used up the good ones) the best seen one at or above JUDGE_MIN is repeated, but not the article
        shown last. If nothing reaches JUDGE_MIN the best one is returned with its low score and the caller says no
        match. (None, None) means nothing to judge or every call failed (judge errors and slow answers drop that
        candidate); the caller then falls back to the cosine pick and the cosine cutoff.
        """
        cands = [m for m in matches if (m.get("metadata") or {}).get("opening")]
        if not cands:
            return None, None
        timeout = self.setting("JUDGE_TIMEOUT", "3")
        floor = self.setting("JUDGE_MIN", "0.2")

        def score(m):
            try:
                return self.judge_one(comment, m["metadata"], timeout)
            except Exception:
                return None

        with ThreadPoolExecutor(len(cands)) as pool:
            scores = list(pool.map(score, cands))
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

    # ----- routes

    def match(self, raw_body):
        try:
            body = json.loads(raw_body) if raw_body else {}
            body = body or {}
            comment = str(body.get("comment", "")).strip()[:MAX_COMMENT_CHARS]
            # Ids the reader has already been shown, oldest first (kept in their own browser, never stored here).
            seen = [int(i) for i in (body.get("seen") or [])[-MAX_SEEN:]]
        except Exception:
            self.record("match", "bad_request")
            return error("bad_request", 400)
        if not comment:
            self.record("match", "bad_request")
            return error("bad_request", 400)
        vector = self.embed(comment)
        matches = self.index.query(vector, int(self.setting("MATCH_POOL", "8")))
        if not matches:
            self.record("match", "no_match", seen=len(seen))
            return error("no_match", 404)
        best = matches[0]["score"]
        wide = best - self.setting("MATCH_WIDE_MARGIN", "0.15")
        matches = [m for m in matches if m["score"] >= wide]
        picked, how = None, ""
        if self.judge_on():
            # With the judge on, match / no match is decided by the judge's own average, not by the cosine: the cosine of a
            # short reaction ("thats boring") is no different from that of gibberish, but the judge tells them apart.
            picked, judge_score = self.judge_pick(comment, matches, seen)
            if picked is not None and judge_score < self.setting("JUDGE_MIN", "0.2"):
                self.record("match", "no_match", "judge_low", best=best, candidates=len(matches), seen=len(seen))
                return error("no_match", 404)
            how = "judged" if picked else "judge_fallback"
        if picked is None:
            # The cutoff only decides match / no match, using the best score; the alternatives are then compared with the best.
            if best < self.setting("MATCH_THRESHOLD", "0.40"):
                self.record("match", "no_match", best=best, seen=len(seen))
                return error("no_match", 404)
            picked = self.choose(matches, seen)
        chosen = picked["id"]
        self.record("match", "matched", how, chosen, best=best, candidates=len(matches), seen=len(seen))
        return self.article_response(chosen, via="match")

    def handle(self, method, path, raw_body=None):
        path = path.rstrip("/")
        try:
            if path == "/api/config" and method == "GET":
                gentle = str(self.env.get("GENTLE_ONLY", "true")).strip().lower() not in ("0", "false", "no", "off")
                return response({"gentleOnly": gentle})
            if path == "/api/match" and method == "POST":
                return self.match(raw_body)
            if path == "/api/articles/random" and method == "GET":
                rid = self.random_id()
                return self.article_response(rid, via="random") if rid else error("no_match", 404)
            if path == "/api/articles/well-known" and method == "GET":
                rid = self.well_known_id()
                return self.article_response(rid, via="well-known") if rid else error("no_match", 404)
            if path.startswith("/api/articles/") and method == "GET":
                tail = path.rsplit("/", 1)[1]
                return self.article_response(tail) if tail.isdigit() else error("not_found", 404)
            return error("not_found", 404)
        except Exception as e:  # never echo request content; the type name is enough to debug
            self.record("error", "server_error", type(e).__name__)
            return response({"error": "server_error", "type": type(e).__name__}, 503)


_app = None


def app():
    """One Reply per warm container: the vectors load once (a cold start reads about 26 MB)."""
    global _app
    if _app is None:
        import boto3  # in the Lambda runtime already; imported here so tests need no AWS

        env = dict(os.environ)
        param = env.get("TYPESAFE_API_KEY_PARAM")  # the SSM parameter holding the judge key, if there is one
        if param and not env.get("TYPESAFE_API_KEY"):
            try:
                env["TYPESAFE_API_KEY"] = boto3.client("ssm").get_parameter(Name=param, WithDecryption=True)["Parameter"]["Value"]
            except Exception:
                pass  # no key: the judge stays off and the cosine pick is used
        _app = Reply(Index.load(), bedrock_embedder(boto3.client("bedrock-runtime")),
                     s3_store(boto3.client("s3"), env["ARTICLES_BUCKET"]), env)
    return _app


if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
    # Load everything while the container initialises: Lambda gives that phase extra CPU for free, so a cold start no
    # longer makes the first reader wait while the vectors and clients load. Only in Lambda: tests and local imports skip it.
    try:
        app()
    except Exception:
        pass  # the first request tries again and reports the error properly


def handler(event, context=None):
    """AWS Lambda entry point for a function URL (payload format 2.0)."""
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    secret = os.environ.get("ORIGIN_SECRET")
    # The function URL has to be public, so CloudFront proves a request came through it with a shared secret header.
    if secret and not hmac.compare_digest(str((event.get("headers") or {}).get("x-origin-secret", "")), secret):
        return error("forbidden", 403)
    body = event.get("body")
    if body and event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    return app().handle(method, event.get("rawPath", "/"), body)
