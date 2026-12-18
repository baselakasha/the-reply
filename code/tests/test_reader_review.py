from collections import Counter

import pytest

from benchmark import reader_review as review


def test_vote_snapshot():
    case = dict(comment="Nice day.", category="Reactions", kind="judges",
                articles=[dict(id="12"), dict(id="17")])
    for choice, expected in [(None, None), ("neither", None), ("A", "12"), ("B", "17")]:
        result = review.snapshot([case], "version", [choice])
        assert result["reviews"][0]["selected"] == expected
        assert result["reviews"][0]["choice"] == choice
    for invalid in ["A", [], ["C"], ["A", "B"]]:
        with pytest.raises(ValueError):
            review.snapshot([case], "version", invalid)


@pytest.mark.skipif(not (review.BASE / "learned/results.json").exists(), reason="Local benchmark required")
def test_blind_panel():
    cases = review.build()
    assert len({c["comment"] for c in cases}) == len(cases) == 24
    assert Counter(c["kind"] for c in cases) == {"judges": 8, "pickers": 8, "archive": 3, "alternative": 5}
    assert set(Counter(c["category"] for c in cases).values()) == {3}
    assert len({a["id"] for c in cases for a in c["articles"]}) == 48
    for c in cases:
        a, b = c["articles"]
        if c["kind"] == "judges":
            assert {(r["grades"]["jev"] >= 3, r["grades"]["deepseek"] >= 3)
                    for r in (a, b)} == {(True, False), (False, True)}
        if c["kind"] == "pickers":
            assert set(c["picks"].values()) == {a["id"], b["id"]}
        if c["kind"] == "archive":
            assert review.SPECIAL[c["comment"]] in {a["id"], b["id"]}
