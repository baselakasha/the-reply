import pytest

from benchmark import remarks as r


def test_realistic_remarks():
    assert len(r.validate(r.COMMENTS)) == 120
    assert all(len(g) == 15 for g in r.COMMENTS.values())
    for text in ["Give me something weird", "News about space telescopes", "Who invented the umbrella?", "Surprise me"]:
        with pytest.raises(ValueError):
            r.validate({"sample": [text]})


def test_shared_criteria_and_fresh_cache():
    state = {"comment": "Well, that's typical."}
    request = r.grading.request(state, r.SYSTEM)
    assert request["messages"][0]["content"] == r.SYSTEM
    assert request != r.grading.request(state, "Different rubric")
    assert all(c in r.SYSTEM for c in r.RUBRIC["criteria"])


def test_prepare_articles(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock

    monkeypatch.setattr(r.grading, "EXPORT", tmp_path)
    monkeypatch.setattr(r, "OUT", tmp_path)
    connect = MagicMock()
    monkeypatch.setattr(r.grading.common, "connect", connect)
    cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [(2, "Headline", "Opening")]
    source = tmp_path / "vectors.ndjson"
    source.write_text('{"id":"2"}\n')
    r.prepare_articles()
    assert json.loads((tmp_path / "articles.json").read_text()) == {"2": "Headline\n\nOpening"}
    source.write_text('{"id":"2"}\n{"id":"3"}\n')
    with pytest.raises(ValueError, match="Missing"):
        r.prepare_articles()
