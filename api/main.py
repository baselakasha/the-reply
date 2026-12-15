"""HTTP layer. Run: uv run uvicorn api.main:app --reload"""
import logging
import os

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .articles import article_by_id, random_article
from .db import connect

log = logging.getLogger("newspaper.api")
app = FastAPI(title="Newspaper API")

# GENTLE_ONLY (default: true) limits every pick to light stories, whatever the client asks for.
# Set GENTLE_ONLY=false to let readers choose with the Gentle edition switch.
GENTLE_ONLY = os.environ.get("GENTLE_ONLY", "true").strip().lower() not in ("0", "false", "no", "off")


@app.get("/api/config")
def get_config():
    return {"gentleOnly": GENTLE_ONLY}


def _respond(load, not_found: str):
    try:
        with connect() as conn:
            article = load(conn)
    except psycopg.Error:
        log.exception("database error while loading an article")
        return JSONResponse({"error": "could not load an article"}, status_code=503)
    if article is None:
        return JSONResponse({"error": not_found}, status_code=404)
    return JSONResponse(article, headers={"cache-control": "no-store"})


# Placeholder for the Cloudflare Worker's POST /api/match: this local API ignores the comment and picks
# at random. (Real matching runs only on the Worker, which embeds the comment with Workers AI.)
@app.post("/api/match")
def post_match():
    return _respond(lambda c: random_article(c, gentle=GENTLE_ONLY), "no_match")


@app.get("/api/articles/random")
def get_random_article(gentle: bool = False):
    return _respond(lambda c: random_article(c, gentle=gentle or GENTLE_ONLY), "no_match")


@app.get("/api/articles/well-known")
def get_well_known_article(gentle: bool = False):
    return _respond(lambda c: random_article(c, gentle=gentle or GENTLE_ONLY, well_known=True), "no_match")


@app.get("/api/articles/{article_id}")
def get_article(article_id: int, gentle: bool = False):
    return _respond(lambda c: article_by_id(c, article_id, gentle=gentle or GENTLE_ONLY), "not_found")
