import json
from types import SimpleNamespace

import pytest

from benchmark import grading, remarks
from benchmark.selection import weights


def test_weights():
    assert weights([(0.39, 1)]) == [0]
    assert weights([(0.6, 1), (0.56, 2), (0.51, 3)]) == pytest.approx([.7, .3, 0])
    assert weights([(0.6, i) for i in range(10)]) == [0.125] * 8 + [0, 0]


def test_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(grading, "OUT", tmp_path)
    path = grading.cache_path("judgments", "a")
    row = {}
    answer = SimpleNamespace(score=3.1, confidence=.7)
    client = SimpleNamespace(system_one=lambda **kw: SimpleNamespace(scores={"reply": answer}))
    grading.evaluate([(row, path, {})], client, remarks.RUBRIC)
    assert json.loads(path.read_text()) == row == dict(score=3.1, confidence=.7)


def test_validate():
    choice = dict(finish_reason="stop", message={"content": '{"score":3.5,"reason":"Fits."}'})
    result = dict(model=grading.MODEL, choices=[choice], usage={})
    assert grading.parse(result)["deepseek"] == 3.5
    choice["message"]["content"] = '{"score":6,"reason":"Oops"}'
    with pytest.raises(ValueError):
        grading.parse(result)


def test_full_comparison_deduplication_and_original_odds():
    from benchmark.report import measure

    group = {"q": [dict(id="1", score=3.5, probability=.75), dict(id="2", score=1, probability=.25)]}
    rows = [dict(id="1", comment="q", jev=3.5, deepseek=2),
            dict(id="2", comment="q", jev=1, deepseek=4)]
    indexes = {"a": group, "b": group}
    result = measure(indexes, rows)
    assert result["agreement"]["counts"] == {"Jev only": 1, "DeepSeek only": 1}
    assert result["jev"]["a"]["good_pick"] == .75
    assert result["deepseek"]["b"]["expected"] == 2.5
    assert result["deepseek"]["a"]["good_pick"] == .25
    assert group["q"][0]["score"] == 3.5
    with pytest.raises(ValueError):
        measure(indexes, rows[:1])
    with pytest.raises(ValueError):
        measure(indexes, rows + rows)
    with pytest.raises(ValueError):
        measure(indexes, [rows[0] | {"jev": 2}, rows[1]])
