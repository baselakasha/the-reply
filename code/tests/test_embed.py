"""The article choice and the Workers AI embed call. No network, no database: HTTP goes to a fake transport."""
import json
import sys

import httpx
import pytest

from embed import workers_ai


def client_replying(status, payload, content_type="application/json"):
    return httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(status, json=payload, headers={"content-type": content_type})))


def test_embed_returns_one_vector_per_text_and_sends_the_right_request():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"result": {"data": [[0.1] * 384, [0.2] * 384]}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    vectors = workers_ai.embed(client, "https://api.example/run", ["a", "b"])
    assert [v[0] for v in vectors] == [0.1, 0.2]
    # The pooling must match how the stored vectors were made, or every comparison is wrong.
    assert seen["body"] == {"text": ["a", "b"], "pooling": "cls"}


def test_embed_reports_the_api_errors():
    client = client_replying(429, {"errors": [{"message": "daily limit"}]})
    with pytest.raises(RuntimeError, match="HTTP 429.*daily limit"):
        workers_ai.embed(client, "https://api.example/run", ["a"])


def test_embed_survives_an_error_that_is_not_json():
    client = client_replying(502, None, content_type="text/html")
    with pytest.raises(RuntimeError, match="HTTP 502"):
        workers_ai.embed(client, "https://api.example/run", ["a"])


@pytest.mark.parametrize("data", [[[0.1] * 384], [[0.1] * 384, [0.1] * 10], []])
def test_embed_rejects_a_reply_with_the_wrong_shape(data):
    client = client_replying(200, {"result": {"data": data}})
    with pytest.raises(RuntimeError, match="unexpected embedding shape"):
        workers_ai.embed(client, "https://api.example/run", ["a", "b"])


def test_pick_ids_takes_only_light_articles_best_first_up_to_the_target(monkeypatch):
    rows = [{"id": 1, "answers": {"grim": 0.0}}, {"id": 2, "answers": {"grim": 0.29}},
            {"id": 3, "answers": {"grim": 0.3}},    # not below the light threshold
            {"id": 4, "answers": {}},               # never asked about grim: treated as grim, so left out
            {"id": 5, "answers": {"grim": 0.1}}]
    monkeypatch.setattr(workers_ai.R, "load", lambda: rows)
    assert workers_ai.pick_ids() == [1, 2, 5]
    monkeypatch.setattr(workers_ai, "TARGET", 2)
    assert workers_ai.pick_ids() == [1, 2]


def test_main_refuses_to_run_without_credentials_and_sends_nothing(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["workers_ai"])
    monkeypatch.setattr(workers_ai.common, "load_env", lambda: None)
    monkeypatch.setattr(workers_ai.common, "connect", lambda: pytest.fail("must not connect to the database"))
    monkeypatch.setattr(workers_ai.httpx, "Client", lambda *a, **k: pytest.fail("must not send anything"))
    with pytest.raises(SystemExit, match="Nothing was sent"):
        workers_ai.main()
