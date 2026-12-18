"""The embedding and upload scripts. No network, no database: HTTP goes to a fake transport, SQL to a fake cursor."""
import json
import sys

import httpx
import pytest

from embed import export_articles, upload_r2, workers_ai

# --- workers_ai ------------------------------------------------------------------------------------------------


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


def test_the_vector_settings_match_between_the_script_and_the_worker():
    # The stored vectors and the vectors made from a comment must come from the same model and pooling.
    source = (workers_ai.__file__.rsplit("/embed/", 1)[0] + "/worker/src/entry.py")
    text = open(source).read()
    assert f'MODEL = "{workers_ai.MODEL}"' in text
    assert f'POOLING = "{workers_ai.POOL}"' in text


# --- export_articles -------------------------------------------------------------------------------------------

class ExportCursor:
    """Answers the two queries the export makes: the id list, then one embedding per article."""

    def __init__(self, ids):
        self.ids, self.last, self.limit = ids, None, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.last = (sql, params)
        if "ORDER BY article_id" in sql:
            self.limit = None  # the export applies --count itself, after choosing the articles

    def fetchall(self):
        ids = self.ids if self.limit is None else self.ids[: self.limit]
        return [(i,) for i in ids]

    def fetchone(self):
        return (f"[0.5, {self.last[1][0]}]",)


class ExportConn:
    def __init__(self, ids):
        self.cursor_obj = ExportCursor(ids)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self.cursor_obj


def run_export(monkeypatch, tmp_path, ids, *extra, chosen=None):
    articles = {
        1: {"id": 1, "title": "First", "source": "wikinews", "publishedAt": "2009-03-04T00:00:00+00:00", "rail": {"nearby": []},
            "bodyHtml": "<p>It  begins</p><p>here.</p>"},
        2: {"id": 2, "title": "T" * 500, "source": "globalvoices", "publishedAt": None, "rail": {"nearby": []},
            "bodyHtml": " ".join(f"w{n}" for n in range(400))},
        3: {"id": 3, "title": "Third", "source": "wikinews", "publishedAt": "2015-01-01T00:00:00+00:00", "rail": {},
            "bodyHtml": "<p>Third body.</p>"},
    }
    monkeypatch.setattr(export_articles.common, "load_env", lambda: None)
    monkeypatch.setattr(export_articles.common, "connect", lambda: ExportConn(ids))
    monkeypatch.setattr(export_articles.A, "article_by_id", lambda conn, i, gentle: articles[i])
    monkeypatch.setattr(export_articles, "pick_ids", lambda: chosen if chosen is not None else ids)
    monkeypatch.setattr(sys, "argv", ["export_articles", str(tmp_path / "out"), *extra])
    export_articles.main()
    return tmp_path / "out"


def test_export_writes_one_json_file_per_article_without_a_rail(monkeypatch, tmp_path):
    out = run_export(monkeypatch, tmp_path, [1, 2])
    assert sorted(p.name for p in (out / "articles").iterdir()) == ["1.json", "2.json"]
    first = json.loads((out / "articles" / "1.json").read_text())
    assert first["title"] == "First"
    assert "rail" not in first  # the Worker adds its own rail, and splices it in after the last "}"


def test_export_writes_vectors_with_metadata(monkeypatch, tmp_path):
    out = run_export(monkeypatch, tmp_path, [1, 2])
    lines = [json.loads(line) for line in (out / "vectors.ndjson").read_text().splitlines()]
    assert [line["id"] for line in lines] == ["1", "2"]  # Vectorize ids are strings
    assert lines[0]["values"] == [0.5, 1]
    assert lines[0]["metadata"] == {"title": "First", "source": "wikinews", "year": 2009, "opening": "It begins here."}
    assert lines[1]["metadata"]["year"] is None  # an article with no date
    assert len(lines[1]["metadata"]["title"]) == 200  # Vectorize metadata is size-limited
    assert len(lines[1]["metadata"]["opening"].split()) == 150  # the opening the optional judge reads, cut to the benchmark's length


def test_export_skips_embeddings_that_are_no_longer_chosen(monkeypatch, tmp_path):
    out = run_export(monkeypatch, tmp_path, [1, 2, 3], chosen=[1, 3])
    assert sorted(p.name for p in (out / "articles").iterdir()) == ["1.json", "3.json"]


def test_export_count_limits_how_many_are_written(monkeypatch, tmp_path):
    out = run_export(monkeypatch, tmp_path, [1, 2, 3], "--count", "1")
    assert [p.name for p in (out / "articles").iterdir()] == ["1.json"]
    assert len((out / "vectors.ndjson").read_text().splitlines()) == 1


# --- upload_r2 -------------------------------------------------------------------------------------------------

def test_read_env_parses_a_dotenv_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text('# comment\nA=1\nB = "two"\nC=\'three\'\nD=with=equals\n\nnot a pair\n')
    assert upload_r2.read_env(str(env)) == {"A": "1", "B": "two", "C": "three", "D": "with=equals"}


@pytest.fixture
def fake_cloudflare(monkeypatch, tmp_path):
    """Routes upload_r2's HTTP to a fake R2 API. `state` records the PUTs, and what is already in the bucket."""
    state = {"puts": [], "present": [], "fail_first": {}, "token_seen": set(), "list_calls": 0}

    def handler(request):
        state["token_seen"].add(request.headers.get("authorization"))
        name = request.url.path.rsplit("/", 1)[-1]
        if request.method == "PUT":
            if state["fail_first"].get(name, 0) > 0:
                state["fail_first"][name] -= 1
                return httpx.Response(429)
            state["puts"].append((name, request.content))
            return httpx.Response(200, json={"success": True})
        state["list_calls"] += 1
        return httpx.Response(200, json={"success": True, "result": [{"key": f"articles/{n}"} for n in state["present"]],
                                         "result_info": {"is_truncated": False}})

    real_client = httpx.Client
    monkeypatch.setattr(upload_r2.httpx, "Client",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(upload_r2, "read_env", lambda path: {"CLOUDFLARE_ACCOUNT_ID": "acct", "CLOUDFLARE_API_TOKEN": "tok"})
    monkeypatch.setattr(upload_r2.time, "sleep", lambda s: None)
    export = tmp_path / "export"
    (export / "articles").mkdir(parents=True)
    for n in (1, 2, 3):
        (export / "articles" / f"{n}.json").write_text(json.dumps({"id": n}))
    state["export"] = export
    return state


def run_upload(state, monkeypatch, *extra):
    monkeypatch.setattr(sys, "argv", ["upload_r2", str(state["export"]), *extra])
    upload_r2.main()


def test_upload_sends_every_file_with_the_token(fake_cloudflare, monkeypatch, capsys):
    run_upload(fake_cloudflare, monkeypatch)
    assert sorted(n for n, _ in fake_cloudflare["puts"]) == ["1.json", "2.json", "3.json"]
    assert dict(fake_cloudflare["puts"])["2.json"] == b'{"id": 2}'
    assert fake_cloudflare["token_seen"] == {"Bearer tok"}
    out = capsys.readouterr().out
    assert "3/3 uploaded" in out
    assert "tok" not in out  # credentials are never printed


def test_upload_retries_a_throttled_file(fake_cloudflare, monkeypatch, capsys):
    fake_cloudflare["fail_first"] = {"2.json": 2}
    run_upload(fake_cloudflare, monkeypatch)
    assert sorted(n for n, _ in fake_cloudflare["puts"]) == ["1.json", "2.json", "3.json"]
    assert "3/3 uploaded" in capsys.readouterr().out


def test_upload_reports_a_file_it_gives_up_on(fake_cloudflare, monkeypatch, capsys):
    fake_cloudflare["fail_first"] = {"2.json": 99}
    run_upload(fake_cloudflare, monkeypatch)
    out = capsys.readouterr().out
    assert "2/3 uploaded" in out
    assert "FAILED 2.json" in out


def test_upload_missing_only_skips_what_is_already_in_the_bucket(fake_cloudflare, monkeypatch, capsys):
    fake_cloudflare["present"] = ["1.json", "3.json"]
    run_upload(fake_cloudflare, monkeypatch, "--missing-only")
    assert [n for n, _ in fake_cloudflare["puts"]] == ["2.json"]
    assert "2 already in the bucket, 1 missing" in capsys.readouterr().out
