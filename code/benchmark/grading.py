"""Shared cache and grading clients. Callers supply the dataset and rubric."""
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from typesafe_sdk import Score, TypeSafeClient

from ingest import common
from ranking import questions
from ranking.summarize import MODEL
from .selection import weights

EXPORT = common.ROOT / "data/export"
OUT = common.ROOT / "data/benchmark"


def cache_path(folder, *inputs):
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    return OUT / folder / f"{digest}.json"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)


def article_jobs(matches, count, comments, rubric):
    for category, texts in comments.items():
        for text in texts:
            hits = matches[text]
            if len(hits) != count:
                raise ValueError(f"Expected {count} candidates")
            for (sim, aid), probability in zip(hits, weights(hits), strict=True):
                path = EXPORT / "articles" / f"{int(aid)}.json"
                if not path.exists():  # candidates that are not in the live index (benchmark.pool_export)
                    path = OUT / "pool/articles" / path.name
                    if not path.exists():
                        raise FileNotFoundError(f"article {aid} is in neither the live export nor data/benchmark/pool")
                art = json.loads(path.read_text())
                body = HTMLParser(art["bodyHtml"]).text(separator=" ", strip=True)
                state = dict(comment=text, article=dict(title=art["title"], opening=questions.opening(body)))
                path = cache_path("judgments", questions.MODEL, rubric, state)
                row = dict(category=category, comment=text, id=aid, title=art["title"],
                           url=art["url"], similarity=sim, probability=probability)
                yield row, path, state


def evaluate(jobs, client, rubric, workers=4):
    def judge(job):
        row, path, state = job
        response = client.system_one(state=state, questions={"reply": Score(**rubric)}, model=questions.MODEL)
        answer = response.scores["reply"]
        if not 0 <= answer.score <= 5:
            raise ValueError("Invalid reply score")
        result = dict(score=answer.score, confidence=answer.confidence)
        save(path, result)
        row.update(result)

    with ThreadPoolExecutor(workers) as pool:
        for i, _ in enumerate(pool.map(judge, jobs), 1):
            if i % (500 if len(jobs) > 2000 else 20) == 0:
                print(f"Judged {i}/{len(jobs)}", flush=True)


def score_jobs(jobs, run, rubric, workers=4):
    pending = []
    for row, path, state in jobs:
        if path.exists():
            row.update(json.loads(path.read_text()))
        else:
            pending.append((row, path, state))
    print(f"{len(pending)} new Jev judgments required", flush=True)
    if pending:
        if not run:
            return False
        key = os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]
        with TypeSafeClient(api_key=key) as client:
            evaluate(pending, client, rubric, workers)
    return True


def request(state, system):
    return dict(model=MODEL, temperature=0, max_tokens=150, reasoning={"enabled": False},
                response_format={"type": "json_object"},
                provider={"max_price": {"prompt": .2, "completion": 1}},
                messages=[dict(role="system", content=system),
                          dict(role="user", content=json.dumps(state, ensure_ascii=False))])


def parse(result):
    c = result["choices"][0]
    if result["model"] != MODEL or c["finish_reason"] != "stop":
        raise ValueError("Unexpected model or incomplete answer")
    answer = json.loads(c["message"]["content"])
    score, reason = answer["score"], answer["reason"]
    if type(score) not in (float, int) or not 0 <= score <= 5 or not isinstance(reason, str) or not reason.strip():
        raise ValueError("Invalid judgment")
    return dict(deepseek=score, reason=reason.strip(), model=MODEL, usage=result["usage"])


def judge(pending, workers, system):
    common.load_env()
    token = os.environ["OPENROUTER_API_KEY"]

    def one(job):
        path, state = job
        for attempt in range(3):
            try:
                r = client.post("https://openrouter.ai/api/v1/chat/completions", json=request(state, system))
                if r.status_code in (400, 401, 402, 403, 404):
                    raise RuntimeError(f"OpenRouter HTTP {r.status_code}")
                r.raise_for_status()
                save(path, parse(r.json()))
                return
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    with httpx.Client(timeout=60, headers={"Authorization": f"Bearer {token}"}) as client:
        one(pending[0])
        with ThreadPoolExecutor(workers) as pool:
            for n, _ in enumerate(pool.map(one, pending[1:], buffersize=workers*20), 2):
                if n % 100 == 0:
                    print(f"Completed {n}/{len(pending)}", flush=True)
