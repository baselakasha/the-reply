"""The AWS Lambda (lambda_app/handler.py): which article a comment gets, and how the API answers.

Same behaviour as the Cloudflare Worker (tests/test_worker.py). Bedrock, S3 and the judge are replaced by small fakes, and the
vectors are tiny hand-made ones, so nothing here touches the network, AWS or the real .env.
"""
import base64
import json
import math
import random
import re
from pathlib import Path

import numpy as np
import pytest

from lambda_app import handler as lam

QUERY = [1.0, 0.0]


def unit(score):
    """A unit vector whose cosine with QUERY is `score`."""
    return [score, math.sqrt(1 - score * score)]


class FakeStore:
    """S3: a dict of key -> text, with `get_text` and a sorted `first_key_after`."""

    def __init__(self, objects):
        self.objects = objects

    def get_text(self, key):
        return self.objects.get(key)

    def first_key_after(self, prefix, start):
        keys = sorted(k for k in self.objects if k.startswith(prefix) and (start is None or k > start))
        return keys[0] if keys else None


class Calls:
    """Records the texts that were embedded and the log lines that were written."""

    def __init__(self):
        self.embedded, self.logs = [], []


def make_reply(scores, articles=None, post=None, extra_meta=None, **env):
    """A Reply whose articles have the given cosine scores with the comment (QUERY), best first."""
    ids = list(scores)
    meta = [{"title": f"Title {i}", "source": "wikinews", "year": 2010, "opening": f"Opening {i}", **(extra_meta or {})} for i in ids]
    index = lam.Index([unit(scores[i]) for i in ids], ids, meta)
    calls = Calls()

    def embed(text):
        calls.embedded.append(text)
        return QUERY

    if articles is None:
        articles = {f"articles/{i}.json": json.dumps({"id": int(i)}) for i in ids}
    reply = lam.Reply(index, embed, FakeStore(articles), env=env, post=post or (lambda *a: (_ for _ in ()).throw(AssertionError("no judge call expected"))),
                      log=calls.logs.append)
    reply.calls = calls
    return reply


def post_match(reply, comment="hello", seen=()):
    return reply.handle("POST", "/api/match", json.dumps({"comment": comment, "seen": list(seen)}))


def body(res):
    return json.loads(res["body"])


# ---------------------------------------------------------------- the in-memory index

class TestIndex:
    def test_the_closest_articles_come_first_with_their_metadata(self):
        index = lam.Index([unit(0.3), unit(0.9), unit(0.6)], [10, 20, 30], [{"title": "a"}, {"title": "b"}, {"title": "c"}])
        out = index.query(QUERY, 2)
        assert [m["id"] for m in out] == ["20", "30"]
        assert out[0]["score"] == pytest.approx(0.9, abs=1e-6)
        assert out[0]["metadata"] == {"title": "b"}

    def test_asking_for_more_than_there_are_returns_them_all(self):
        assert len(lam.Index([unit(0.3), unit(0.5)], [1, 2], [{}, {}]).query(QUERY, 8)) == 2

    def test_nearby_never_includes_the_article_itself(self):
        index = lam.Index([unit(0.30), unit(0.31), unit(0.9)], [1, 2, 3], [{}, {}, {}])
        assert [m["id"] for m in index.nearby(1, 3)] == ["2", "3"]

    def test_nearby_of_an_unknown_article_is_empty(self):
        assert lam.Index([unit(0.3)], [1], [{}]).nearby(99, 3) == []


# ---------------------------------------------------------------- choosing

def candidates(*pairs):
    return [{"id": str(i), "score": s} for i, s in pairs]


def picks(reply, matches, seen, n=300):
    random.seed(1234)
    return {int(reply.choose(matches, seen)["id"]) for _ in range(n)}


class TestChoose:
    def test_picks_only_among_those_close_to_the_best(self):
        reply = make_reply({1: 0.5})
        assert picks(reply, candidates((1, 0.60), (2, 0.58), (3, 0.40)), []) == {1, 2}

    def test_a_single_match_is_always_chosen(self):
        assert picks(make_reply({1: 0.5}), candidates((1, 0.5)), []) == {1}

    def test_the_margin_is_a_setting(self):
        reply = make_reply({1: 0.5}, MATCH_MARGIN="0")
        assert picks(reply, candidates((1, 0.60), (2, 0.59)), []) == {1}

    def test_skips_articles_the_reader_has_seen(self):
        assert picks(make_reply({1: 0.5}), candidates((1, 0.60), (2, 0.59)), [1]) == {2}

    def test_falls_back_to_a_less_close_unseen_article_before_repeating(self):
        assert picks(make_reply({1: 0.5}), candidates((1, 0.60), (2, 0.59), (3, 0.40)), [1, 2]) == {3}

    def test_when_everything_was_seen_it_repeats_but_never_the_one_shown_last(self):
        assert picks(make_reply({1: 0.5}), candidates((1, 0.60), (2, 0.59)), [1, 2]) == {1}

    def test_when_the_only_match_was_seen_it_is_shown_again(self):
        assert picks(make_reply({1: 0.5}), candidates((1, 0.60)), [1]) == {1}

    def test_a_better_score_is_more_likely_to_be_chosen(self):
        reply = make_reply({1: 0.5}, MATCH_MARGIN="0.2")
        random.seed(7)
        counts = {1: 0, 2: 0}
        for _ in range(2000):
            counts[int(reply.choose(candidates((1, 0.60), (2, 0.42)), [])["id"])] += 1
        assert counts[1] > counts[2]


# ---------------------------------------------------------------- /api/match

class TestMatch:
    def test_returns_the_best_article_with_a_side_rail(self):
        reply = make_reply({1: 0.9, 2: 0.5, 3: 0.4, 4: 0.3}, MATCH_MARGIN="0")
        res = post_match(reply)
        assert res["statusCode"] == 200
        data = body(res)
        assert data["id"] == 1
        assert [n["id"] for n in data["rail"]["nearby"]] and 1 not in [n["id"] for n in data["rail"]["nearby"]]
        assert data["rail"]["nearby"][0]["title"].startswith("Title")
        assert data["rail"]["nearby"][0]["publishedAt"] == "2010-01-01"

    def test_the_response_is_never_cached(self):
        assert post_match(make_reply({1: 0.9}))["headers"]["cache-control"] == "no-store"

    def test_a_long_comment_is_cut_before_it_is_embedded(self):
        reply = make_reply({1: 0.9})
        post_match(reply, "x" * 5000)
        assert len(reply.calls.embedded[0]) == lam.MAX_COMMENT_CHARS

    @pytest.mark.parametrize("raw", [None, "", "{}", '{"comment": ""}', '{"comment": "   "}'])
    def test_an_empty_comment_is_a_bad_request(self, raw):
        assert make_reply({1: 0.9}).handle("POST", "/api/match", raw)["statusCode"] == 400

    def test_a_body_that_is_not_json_is_a_bad_request(self):
        assert make_reply({1: 0.9}).handle("POST", "/api/match", "not json")["statusCode"] == 400

    def test_a_seen_list_that_is_not_numbers_is_a_bad_request(self):
        assert make_reply({1: 0.9}).handle("POST", "/api/match", '{"comment": "hi", "seen": ["a"]}')["statusCode"] == 400

    def test_a_best_score_under_the_threshold_is_no_match(self):
        res = post_match(make_reply({1: 0.39}))
        assert res["statusCode"] == 404 and body(res) == {"error": "no_match"}

    def test_a_score_exactly_at_the_threshold_is_a_match(self):
        stored = make_reply({1: 0.9}).index.query(QUERY, 1)[0]["score"]  # float32 does not hold 0.9 exactly
        assert post_match(make_reply({1: 0.9}, MATCH_THRESHOLD=str(stored)))["statusCode"] == 200
        assert post_match(make_reply({1: 0.9}, MATCH_THRESHOLD=str(stored + 1e-6)))["statusCode"] == 404

    def test_runners_up_far_below_the_best_are_never_shown(self):
        reply = make_reply({1: 0.9, 2: 0.5}, MATCH_MARGIN="0.5")
        seen_ids = {body(post_match(reply))["id"] for _ in range(60)}
        assert seen_ids == {1}

    def test_only_the_most_recent_seen_ids_count(self):
        reply = make_reply({1: 0.9, 2: 0.89}, MATCH_MARGIN="0.5")
        old_first = [1] + list(range(1000, 1000 + lam.MAX_SEEN))  # 1 is older than the window, so it counts as unseen
        random.seed(3)
        assert 1 in {body(post_match(reply, seen=old_first))["id"] for _ in range(60)}

    def test_the_comment_is_never_echoed_back_or_logged(self):
        reply = make_reply({1: 0.9})
        secret = "my private words xyzzy"
        res = post_match(reply, secret)
        assert secret not in res["body"]
        assert not any(secret in line or "xyzzy" in line for line in reply.calls.logs)

    def test_a_match_whose_article_is_missing_from_storage_is_not_found(self):
        res = post_match(make_reply({1: 0.9}, articles={}))
        assert res["statusCode"] == 404 and body(res) == {"error": "not_found"}


# ---------------------------------------------------------------- the judge

def judge_answers(value):
    return {"answers": {k: {"noul": value} for k in lam.JUDGE_QUESTIONS}}


def judge_by_opening(table, calls=None):
    """A fake judge: the score depends on the candidate's opening ("Opening 2" -> table[2])."""
    def post(url, headers, payload, timeout):
        if calls is not None:
            calls.append((url, headers, json.loads(payload), timeout))
        n = int(re.search(r"Opening (\d+)", payload).group(1))
        value = table[n]
        if value == "boom":
            raise RuntimeError("judge down")
        return 200, judge_answers(value)
    return post


JUDGE_ON = {"JUDGE": "true", "TYPESAFE_API_KEY": "k", "MATCH_MARGIN": "0"}


class TestJudge:
    def test_the_candidate_the_judge_likes_best_is_shown_even_if_its_cosine_is_lower(self):
        reply = make_reply({1: 0.9, 2: 0.8}, post=judge_by_opening({1: 0.3, 2: 0.9}), **JUDGE_ON)
        assert body(post_match(reply))["id"] == 2

    def test_the_five_answers_are_averaged(self):
        def post(url, headers, payload, timeout):
            answers = {k: {"noul": v} for k, v in zip(lam.JUDGE_QUESTIONS, [1, 1, 0, 0, 0])}
            return 200, {"answers": answers}
        reply = make_reply({1: 0.9}, post=post, **JUDGE_ON)
        assert reply.judge_one("c", {"title": "t", "opening": "o"}, 3) == pytest.approx(0.4)

    def test_the_judge_decides_match_or_no_match_not_the_cosine(self):
        reply = make_reply({1: 0.95}, post=judge_by_opening({1: 0.05}), **JUDGE_ON)
        res = post_match(reply)
        assert res["statusCode"] == 404 and body(res) == {"error": "no_match"}

    def test_a_short_reaction_with_a_low_cosine_still_matches_when_the_judge_likes_it(self):
        reply = make_reply({1: 0.1}, post=judge_by_opening({1: 0.8}), **JUDGE_ON)
        assert post_match(reply)["statusCode"] == 200

    def test_the_floor_is_the_judge_min_setting(self):
        reply = make_reply({1: 0.9}, post=judge_by_opening({1: 0.5}), JUDGE_MIN="0.6", **JUDGE_ON)
        assert post_match(reply)["statusCode"] == 404

    def test_if_every_call_fails_the_cosine_cutoff_applies_again(self):
        assert post_match(make_reply({1: 0.9}, post=judge_by_opening({1: "boom"}), **JUDGE_ON))["statusCode"] == 200
        assert post_match(make_reply({1: 0.2}, post=judge_by_opening({1: "boom"}), **JUDGE_ON))["statusCode"] == 404

    def test_a_failed_call_drops_that_candidate_only(self):
        reply = make_reply({1: 0.9, 2: 0.8}, post=judge_by_opening({1: "boom", 2: 0.6}), **JUDGE_ON)
        assert body(post_match(reply))["id"] == 2

    def test_a_bad_status_counts_as_a_failure(self):
        reply = make_reply({1: 0.9}, post=lambda *a: (500, None), **JUDGE_ON)
        assert post_match(reply)["statusCode"] == 200  # fell back to the cosine pick
        assert any('"judge_fallback"' in line for line in reply.calls.logs)

    def test_a_slow_judge_is_cut_off_by_the_timeout_setting(self):
        seen_timeouts = []
        reply = make_reply({1: 0.9}, post=lambda u, h, p, t: (seen_timeouts.append(t), (200, judge_answers(0.9)))[1],
                           JUDGE_TIMEOUT="1.5", **JUDGE_ON)
        post_match(reply)
        assert seen_timeouts == [1.5]

    def test_off_by_default_no_call_is_made(self):
        assert post_match(make_reply({1: 0.9}))["statusCode"] == 200  # the default post raises if it is called

    def test_the_switch_alone_is_not_enough_without_the_key(self):
        assert post_match(make_reply({1: 0.9}, JUDGE="true"))["statusCode"] == 200

    def test_candidates_without_an_opening_are_not_judged(self):
        reply = make_reply({1: 0.9}, extra_meta={"opening": ""}, **JUDGE_ON)
        assert post_match(reply)["statusCode"] == 200

    def test_the_request_has_the_comment_the_opening_and_the_key(self):
        calls = []
        reply = make_reply({1: 0.9}, post=judge_by_opening({1: 0.9}, calls), **JUDGE_ON)
        post_match(reply, "my comment")
        url, headers, payload, _ = calls[0]
        assert url == lam.JUDGE_URL
        assert headers["authorization"] == "Bearer k"
        assert payload["state"] == {"comment": "my comment", "article": {"title": "Title 1", "opening": "Opening 1"}}
        assert payload["model"] == lam.JUDGE_MODEL and set(payload["questions"]) == set(lam.JUDGE_QUESTIONS)

    def test_seen_articles_are_not_shown_again(self):
        reply = make_reply({1: 0.9, 2: 0.8}, post=judge_by_opening({1: 0.9, 2: 0.5}), **JUDGE_ON)
        assert body(post_match(reply, seen=[1]))["id"] == 2

    def test_when_no_unseen_candidate_is_good_enough_the_best_seen_one_is_repeated(self):
        reply = make_reply({1: 0.9, 2: 0.8}, post=judge_by_opening({1: 0.9, 2: 0.1}), **JUDGE_ON)
        assert body(post_match(reply, seen=[1]))["id"] == 1

    def test_everything_seen_and_nothing_good_is_still_no_match(self):
        reply = make_reply({1: 0.9}, post=judge_by_opening({1: 0.1}), **JUDGE_ON)
        assert post_match(reply, seen=[1])["statusCode"] == 404

    def test_usage_data_says_how_it_was_picked_and_never_holds_the_comment(self):
        reply = make_reply({1: 0.9}, post=judge_by_opening({1: 0.9}), **JUDGE_ON)
        post_match(reply, "secret words")
        usage = [json.loads(line)["usage"] for line in reply.calls.logs]
        assert {"event": "match", "outcome": "matched", "detail": "judged"}.items() <= usage[0].items()
        assert not any("secret" in line for line in reply.calls.logs)

    def test_the_questions_match_the_benchmark(self):
        src = (Path(__file__).resolve().parents[1] / "benchmark" / "judge_variants.py").read_text()
        for name in lam.JUDGE_QUESTIONS:
            assert name in src


# ---------------------------------------------------------------- the other routes

class TestRoutes:
    @pytest.mark.parametrize("setting,expected", [("true", True), ("false", False), ("0", False), ("off", False), ("yes", True)])
    def test_config_reports_gentle_only(self, setting, expected):
        assert body(make_reply({1: 0.9}, GENTLE_ONLY=setting).handle("GET", "/api/config")) == {"gentleOnly": expected}

    def test_config_defaults_to_gentle(self):
        assert body(make_reply({1: 0.9}).handle("GET", "/api/config")) == {"gentleOnly": True}

    def test_config_is_get_only(self):
        assert make_reply({1: 0.9}).handle("POST", "/api/config")["statusCode"] == 404

    def test_an_article_by_id(self):
        data = body(make_reply({7: 0.9}).handle("GET", "/api/articles/7"))
        assert data["id"] == 7 and "rail" in data

    def test_an_unknown_article_is_not_found(self):
        assert make_reply({7: 0.9}).handle("GET", "/api/articles/8")["statusCode"] == 404

    def test_a_non_numeric_id_is_not_found(self):
        assert make_reply({7: 0.9}).handle("GET", "/api/articles/abc")["statusCode"] == 404

    def test_a_trailing_slash_is_fine(self):
        assert make_reply({7: 0.9}).handle("GET", "/api/articles/7/")["statusCode"] == 200

    def test_random_returns_a_stored_article(self):
        random.seed(5)
        assert body(make_reply({3: 0.9, 9: 0.5}).handle("GET", "/api/articles/random"))["id"] in (3, 9)

    def test_random_wraps_to_the_first_key_past_the_end(self):
        reply = make_reply({3: 0.9})
        assert reply.random_id() == 3  # whatever the random start, there is one article

    def test_random_with_no_articles_is_no_match(self):
        assert make_reply({1: 0.9}, articles={}).handle("GET", "/api/articles/random")["statusCode"] == 404

    def test_well_known_uses_the_list_when_there_is_one(self):
        articles = {"articles/1.json": '{"id": 1}', "articles/2.json": '{"id": 2}', "meta/wellknown.json": "[2]"}
        assert body(make_reply({1: 0.9, 2: 0.8}, articles=articles).handle("GET", "/api/articles/well-known"))["id"] == 2

    def test_well_known_falls_back_to_random(self):
        assert make_reply({1: 0.9}).handle("GET", "/api/articles/well-known")["statusCode"] == 200

    def test_an_unknown_route_is_not_found(self):
        assert make_reply({1: 0.9}).handle("GET", "/api/nope")["statusCode"] == 404

    def test_a_failure_is_a_503_that_names_only_the_error_type(self):
        reply = make_reply({1: 0.9})

        def boom(text):
            raise ValueError("secret detail")
        reply.embed = boom
        res = post_match(reply, "hello")
        assert res["statusCode"] == 503 and body(res) == {"error": "server_error", "type": "ValueError"}
        assert "secret" not in res["body"]

    def test_a_failing_side_rail_never_fails_the_page(self):
        reply = make_reply({1: 0.9})
        reply.index.nearby = lambda *a: (_ for _ in ()).throw(RuntimeError("x"))
        assert body(reply.handle("GET", "/api/articles/1"))["rail"] == {"nearby": []}

    def test_a_failing_log_never_fails_a_request(self):
        reply = make_reply({1: 0.9})
        reply.log = lambda line: (_ for _ in ()).throw(RuntimeError("logs are down"))
        assert reply.handle("GET", "/api/articles/1")["statusCode"] == 200


# ---------------------------------------------------------------- the Lambda entry point

class TestEntryPoint:
    def test_a_function_url_event_is_routed_and_a_base64_body_is_decoded(self, monkeypatch):
        reply = make_reply({1: 0.9})
        monkeypatch.setattr(lam, "_app", reply)
        raw = base64.b64encode(json.dumps({"comment": "hello"}).encode()).decode()
        event = {"rawPath": "/api/match", "requestContext": {"http": {"method": "POST"}}, "body": raw, "isBase64Encoded": True}
        res = lam.handler(event)
        assert res["statusCode"] == 200 and json.loads(res["body"])["id"] == 1
        assert reply.calls.embedded == ["hello"]

    def event(self, headers=None):
        return {"rawPath": "/api/config", "requestContext": {"http": {"method": "GET"}}, "headers": headers or {}}

    def test_with_an_origin_secret_set_a_request_without_it_is_refused(self, monkeypatch):
        monkeypatch.setattr(lam, "_app", make_reply({1: 0.9}))
        monkeypatch.setenv("ORIGIN_SECRET", "s3cret")
        assert lam.handler(self.event())["statusCode"] == 403
        assert lam.handler(self.event({"x-origin-secret": "wrong"}))["statusCode"] == 403

    def test_with_the_right_origin_secret_the_request_goes_through(self, monkeypatch):
        monkeypatch.setattr(lam, "_app", make_reply({1: 0.9}))
        monkeypatch.setenv("ORIGIN_SECRET", "s3cret")
        assert lam.handler(self.event({"x-origin-secret": "s3cret"}))["statusCode"] == 200

    def test_importing_the_module_loads_nothing_outside_lambda(self):
        # The eager load at the bottom of handler.py only runs inside Lambda: here the app must still be unset.
        import importlib
        import os
        assert "AWS_LAMBDA_FUNCTION_NAME" not in os.environ
        assert importlib.reload(lam)._app is None

    def test_a_plain_get_event(self, monkeypatch):
        monkeypatch.setattr(lam, "_app", make_reply({1: 0.9}))
        res = lam.handler({"rawPath": "/api/config", "requestContext": {"http": {"method": "GET"}}})
        assert json.loads(res["body"]) == {"gentleOnly": True}
