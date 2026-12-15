"""The rank: how Jev's answers become one number. The wording of the questions is not tested, only the arithmetic."""
import pytest

from ranking import questions as q


def answers(**over):
    base = {"funny": 0.0, "surprising": 0.0, "human_interest": 0.0, "famous_figure": 0.0,
            "major_event": 0.0, "routine": 0.0, "engaging": 0.0}
    return {**base, **over}


@pytest.mark.parametrize("p, expected", [
    (0.0, "no"), (0.29, "no"), (0.3, "unsettled"), (0.5, "unsettled"), (0.7, "unsettled"),
    (0.71, "yes"), (1.0, "yes"),
])
def test_verdict_thresholds(p, expected):
    # The edges belong to "unsettled": only strictly below NO or strictly above YES is a decision.
    assert q.verdict(p) == expected


def test_composite_of_nothing_is_zero():
    assert q.composite(answers())["rank"] == 0


def test_engaging_is_scaled_to_0_1():
    top = len(q.ENGAGING["criteria"]) - 1
    assert q.composite(answers(engaging=top))["engaging"] == 1.0
    assert q.composite(answers(engaging=top / 2))["engaging"] == 0.5


def test_quirk_is_the_larger_of_funny_and_surprising():
    assert q.composite(answers(funny=0.2, surprising=0.8))["quirk"] == 0.8
    assert q.composite(answers(funny=0.9, surprising=0.1))["quirk"] == 0.9


def test_known_is_the_larger_of_famous_figure_and_major_event():
    assert q.composite(answers(famous_figure=0.4, major_event=0.9))["known"] == 0.9


def test_routine_is_penalised_only_when_not_famous():
    obscure = q.composite(answers(routine=1.0))
    famous = q.composite(answers(routine=1.0, major_event=1.0))
    assert obscure["routine"] == 1.0
    assert famous["routine"] == 0.0  # a famous result (a cup final) keeps its rank
    assert obscure["rank"] == pytest.approx(q.WEIGHTS["routine"])


def test_rank_is_the_weighted_sum_of_the_parts():
    a = answers(funny=0.5, human_interest=0.4, famous_figure=0.2, routine=0.5, engaging=3)
    parts = q.composite(a)
    expected = sum(q.WEIGHTS[k] * parts[k] for k in q.WEIGHTS)
    assert parts["rank"] == pytest.approx(expected)


def test_a_famous_funny_story_outranks_a_routine_one():
    good = q.composite(answers(funny=0.9, major_event=0.9, engaging=3))["rank"]
    dull = q.composite(answers(routine=0.9, engaging=0))["rank"]
    assert good > dull


def test_weights_cover_exactly_the_parts():
    assert set(q.WEIGHTS) == {"engaging", "quirk", "known", "human", "routine"}


def test_opening_keeps_the_first_words_and_collapses_whitespace():
    assert q.opening("one  two\n\nthree\tfour", words=3) == "one two three"
    assert q.opening("   ") == ""
    assert len(q.opening("word " * 500).split()) == q.OPENING_WORDS


def test_build_state_names_the_publication_and_limits_topics():
    article = {"source": "wikinews", "title": "T", "categories": [f"c{i}" for i in range(20)],
               "body_text": "Some words here."}
    state = q.build_state(article)["article"]
    assert state["publication"] == "Wikinews"
    assert state["topics"] == [f"c{i}" for i in range(8)]
    assert state["opening"] == "Some words here."
    assert q.build_state({**article, "source": "globalvoices"})["article"]["publication"] == "Global Voices"


def test_questions_are_built_for_every_judgment():
    assert set(q.build_questions()) == set(q.NOULS) | {"engaging"}
    assert set(q.build_extra_questions()) == set(q.EXTRA_NOULS)


def test_the_grim_question_is_not_part_of_the_rank():
    # It filters the gentle edition. Folding it into the rank would silently change which stories rank well.
    assert "grim" not in q.NOULS
    assert "grim" not in q.WEIGHTS
