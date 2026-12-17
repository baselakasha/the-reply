import json
from types import SimpleNamespace

import pytest

from benchmark import evaluate as e
from benchmark.report import render, summarize


def test_dataset():
    assert len(e.COMMENTS) == 10
    assert all(len(group) == 2 for group in e.COMMENTS.values())
    assert len({t for group in e.COMMENTS.values() for t in group}) == 20


def test_search():
    lines = [json.dumps(dict(id=str(i), values=[1, i])) for i in range(12)]
    hits = e.nearest({"x": [3, 0]}, lines)["x"]
    assert hits[0] == (1, "0")
    assert len(hits) == 10 and hits[-1][1] == "9"


def test_weights():
    assert e.weights([(0.39, 1)]) == [0]
    assert e.weights([(0.6, 1), (0.56, 2), (0.51, 3)]) == pytest.approx([.7, .3, 0])
    assert e.weights([(0.6, i) for i in range(10)]) == [0.125] * 8 + [0, 0]


def test_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(e, "OUT", tmp_path)
    assert e.embeddings(["a"], False) == {}
    e.save(e.cache_path("queries", e.ai.MODEL, e.ai.POOL, "a"), [1])
    assert e.embeddings(["a"], False) == {"a": [1]}
    path = e.cache_path("judgments", "a")
    row = {}
    answer = SimpleNamespace(score=3.1, confidence=.7)
    client = SimpleNamespace(system_one=lambda **kw: SimpleNamespace(scores={"reply": answer}))
    e.evaluate([(row, path, {})], client)
    assert json.loads(path.read_text()) == row == dict(score=3.1, confidence=.7)


def test_report():
    rows = [dict(score=i, probability=p, comment="<hi>", category="test", title="A&B",
                 url="https://example.com", similarity=.5) for i, p in [(1, .75), (4, .25)]]
    assert summarize(rows) == dict(first=1, best=4, expected=1.75, good=2)
    html = render(rows)
    assert "&lt;hi&gt;" in html and "A&amp;B" in html and "100%" in html


def test_vectorize_preserves_worker_pool():
    def reply(request):
        k = json.loads(request.content)["topK"]
        ids = range(8) if k == 8 else reversed(range(10))
        matches = [dict(id=str(i), score=.6) for i in ids]
        return e.httpx.Response(200, json={"result": {"matches": matches}})

    with e.httpx.Client(transport=e.httpx.MockTransport(reply)) as client:
        hits = e.production_hits(client, "https://example.com", [1])
    assert [aid for _, aid in hits] == list("0123456798")
    assert e.weights(hits)[8:] == [0, 0]
