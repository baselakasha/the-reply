import json
import math
from collections import Counter

import pytest

from benchmark import learned as l
from ranking.reply_model import features, score, shortlist, top_three


def test_complete_comments_held_out_once():
    groups = json.loads(l.Path(l.__file__).with_name("remarks.json").read_text())
    assignment = l.folds(groups)
    assert assignment == l.folds(groups)
    tested = []
    for fold in range(5):
        train, test = l.split(assignment, fold)
        assert len(train) == 96 and len(test) == 24
        assert not set(train).intersection(test)
        assert all(len(set(texts).intersection(test)) == 3 for texts in groups.values())
        tested.extend(test)
    assert Counter(tested) == Counter(sum(groups.values(), []))
    with pytest.raises(ValueError):
        l.folds({"repeat": ["x", "x"]})


def test_missing_text_and_reproducible_score():
    x = features("same old story", .5, None, "", None)
    assert all(math.isfinite(n) for n in x.values())
    model = {"weights": {"similarity": 2, "title_words": 1}}
    assert score(model, x) == score(json.loads(json.dumps(model)), x) == 1
    assert score(model, features("same old story", .5, "Old story")) > 1


def test_selection_and_seen_fallback():
    pool = [("1", .6, 1), ("2", .59, 2), ("3", .5, 1), ("4", .41, 10)]
    assert shortlist(pool)[0][0] == "2"
    assert shortlist(pool, [2])[0][0] == "1"
    assert shortlist(pool, [1, 3, 2])[0][0] == "1"
    assert shortlist(pool[:1], [1]) == pool[:1]
    assert shortlist([("1", .39, 3)]) == shortlist([]) == []
    p = top_three(shortlist(pool))
    assert sum(p.values()) == pytest.approx(1)
    assert p["2"] > p["1"] == p["3"]
    assert top_three([]) == {}


def test_judgments_cannot_change_predictions():
    model = {"weights": {"x": 1}}
    hits = [(.7, "a"), (.69, "b")]
    def run(grades):
        return l.evaluate({k: ({"x": i}, dict(jev=g, deepseek=g, reason="", title="", url="", excerpt=""))
                           for i, (k, g) in enumerate(zip("ab", grades))}, hits, model)
    before, after = run([1, 4]), run([4, 1])
    assert before["probabilities"] == after["probabilities"]
    assert before["metrics"]["learned"]["both"] == after["metrics"]["first"]["both"] == 1
    assert before["metrics"]["first"]["both"] == after["metrics"]["learned"]["both"] == 0


def test_offline_command_missing_inputs(monkeypatch, tmp_path, capsys):
    import sys
    import pytest
    from benchmark import __main__ as cli

    monkeypatch.setattr(sys, "argv", ["benchmark"])
    monkeypatch.setattr(l, "DATA", tmp_path)
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "remarks/results.json" in message and "docs/benchmark.md" in message
