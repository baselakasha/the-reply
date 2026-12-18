import asyncio
import gzip
import json

import httpx
import pytest

from ranking import summarize as s


@pytest.fixture
def article(tmp_path, monkeypatch):
    monkeypatch.setattr(s, "DATA", tmp_path)
    monkeypatch.setattr(s, "OUT", tmp_path / "summaries")
    return dict(id=1, url="https://example.com/news", source="example", title="A story", text="Body")


def test_cache_and_offline_backup(article):
    s.record(article, "A concise summary.", {"cost": .001}, "archive")
    assert s.cached(article | {"id": 9})["id"] == 9
    assert s.cached(article | {"text": "Updated"}) is None
    s.export([article])
    backup, = (s.DATA / "backups").glob("*.gz")
    assert gzip.decompress(backup.read_bytes()) == (s.OUT / "deepseek.jsonl").read_bytes()
    s.cache_path(article).unlink()
    s.restore([article], backup)
    assert s.cached(article)["summary"] == "A concise summary."
    s.record(article, "Newer summary.", {"cost": .002}, "archive")
    s.restore([article], backup)
    assert s.cached(article)["summary"] == "Newer summary."
    with pytest.raises(SystemExit):
        s.export([article, article | {"title": "Other"}])
    assert json.loads((s.OUT / "deepseek.jsonl").read_text())["summary"] == "A concise summary."


def test_generate_retries_truncated_output(article, monkeypatch):
    seen = []
    def respond(req):
        body = json.loads(req.content)
        assert body["model"] == s.MODEL and body["reasoning"] == {"enabled": False}
        seen.append(req)
        end = "length" if len(seen) == 1 else "stop"
        return httpx.Response(200, json=dict(model=s.MODEL, usage={"cost": .01},
                              choices=[dict(finish_reason=end, message={"content": "The outcome."})]))

    async def skip_wait(_):
        pass

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            assert await s.generate(client, article)

    monkeypatch.setattr(asyncio, "sleep", skip_wait)
    asyncio.run(run())
    assert len(seen) == 2
    assert s.cached(article)["summary"] == "The outcome."


def test_pilot_requires_same_content(article):
    directory = s.DATA / "benchmark/apple"
    directory.mkdir(parents=True)
    (directory / "input.json").write_text(json.dumps([article]))
    (directory / "DeepSeek_1.json").write_text(json.dumps(
        dict(finish="stop", model=s.MODEL, usage={"cost": .01}, output="Already done.")))
    changed = article | {"text": "Different"}
    s.import_pilot([changed, article])
    assert s.cached(changed) is None
    assert s.cached(article)["origin"] == "pilot"


def test_viewer_escapes_article_content(article):
    from ranking.summary_view import render

    html = render([article | {"summary": "</script><b>Unsafe</b>"}])
    assert html.count("</script>") == 1
    assert "Unsafe" in html and "ARCHIVE_DATA" not in html


def test_review_flags():
    from ranking.summary_view import review_flags

    assert review_flags("The article does not report any result.") == ["length", "meta"]
    assert review_flags(" ".join(["word"] * 35)) == []
