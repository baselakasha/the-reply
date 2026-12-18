"""The Cloudflare Worker (worker/src/entry.py): which article a comment gets, and how the API answers.

The Worker runs on Cloudflare's Python runtime, whose modules (`js`, `pyodide`, `workers`) do not exist here. They
are replaced by tiny stand-ins while the file is loaded, and the Cloudflare bindings (Workers AI, Vectorize, R2) are
replaced by in-memory fakes. The Worker's own code is what runs, unchanged.
"""
import asyncio
import importlib.util
import json
import random
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

ENTRY = Path(__file__).resolve().parents[1] / "worker" / "src" / "entry.py"


class FakeResponse:
    def __init__(self, body="", status=200, headers=None):
        self.body, self.status, self.headers = body, status, headers or {}

    def json(self):
        return json.loads(self.body)


class FakeWorkerEntrypoint:
    pass


def FETCH(*args, **kwargs):
    raise AssertionError("the Worker must not call out unless a test sets entry.fetch")


def load_worker():
    """Import entry.py with the Cloudflare-only modules faked."""
    fakes = {
        "js": types.SimpleNamespace(Object=types.SimpleNamespace(fromEntries=None)),
        "pyodide": types.SimpleNamespace(),
        "pyodide.ffi": types.SimpleNamespace(to_js=lambda value, **kw: value),  # the fakes take plain Python
        "workers": types.SimpleNamespace(Response=FakeResponse, WorkerEntrypoint=FakeWorkerEntrypoint,
                                         fetch=lambda *a, **kw: FETCH(*a, **kw)),
    }
    with mock.patch.dict(sys.modules, fakes):
        spec = importlib.util.spec_from_file_location("reply_worker_entry", ENTRY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


entry = load_worker()


def run(coro):
    return asyncio.run(coro)


def vote(id, score):
    return {"id": str(id), "score": score}


class FakeBucket:
    """R2: a dict of key -> text, with `get` and a sorted, prefix-and-startAfter `list`."""

    def __init__(self, objects):
        self.objects = objects

    async def get(self, key):
        if key not in self.objects:
            return None
        text = self.objects[key]
        return types.SimpleNamespace(text=lambda: asyncio.sleep(0, text))

    async def list(self, opts):
        keys = sorted(k for k in self.objects if k.startswith(opts.get("prefix", "")))
        if "startAfter" in opts:
            keys = [k for k in keys if k > opts["startAfter"]]
        return types.SimpleNamespace(objects=[types.SimpleNamespace(key=k) for k in keys[: opts.get("limit", 1000)]])


class FakeVectors:
    def __init__(self, matches=(), nearby=(), fail_nearby=False):
        self.matches, self.nearby_matches, self.fail_nearby = list(matches), list(nearby), fail_nearby
        self.queries, self.by_id_queries = [], []

    async def query(self, vector, opts):
        self.queries.append((vector, opts))
        return {"matches": self.matches}

    async def queryById(self, id, opts):
        self.by_id_queries.append((id, opts))
        if self.fail_nearby:
            raise RuntimeError("vectorize is down")
        return {"matches": self.nearby_matches}


class FakeAI:
    def __init__(self):
        self.texts = []

    async def run(self, model, payload):
        self.texts.append(payload["text"][0])
        assert model == entry.MODEL and payload["pooling"] == entry.POOLING
        return {"data": [[0.25] * 4]}


class FakeAnalytics:
    """The Analytics Engine binding: keeps every data point written."""

    def __init__(self, fail=False):
        self.points, self.fail = [], fail

    def writeDataPoint(self, point):
        if self.fail:
            raise RuntimeError("analytics is down")
        self.points.append(point)


def make_worker(matches=(), articles=None, nearby=(), fail_nearby=False, analytics=None, **settings):
    worker = entry.Default()
    articles = articles if articles is not None else {f"articles/{m['id']}.json": json.dumps({"id": int(m["id"])}) for m in matches}
    worker.env = types.SimpleNamespace(AI=FakeAI(), VECTORS=FakeVectors(matches, nearby, fail_nearby),
                                       ARTICLES=FakeBucket(articles), **settings)
    if analytics is not None:
        worker.env.ANALYTICS = analytics
    return worker


class FakeRequest:
    def __init__(self, method="GET", path="/", body=None, bad_json=False):
        self.method, self.url, self._body, self._bad = method, f"https://site.example{path}", body, bad_json

    async def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body


def call(worker, method, path, body=None, **kw):
    return run(worker.fetch(FakeRequest(method, path, body, **kw)))


def picks(worker, matches, seen, n=300):
    """Which ids `choose` returns over many draws."""
    random.seed(1234)
    return {int(worker.choose(matches, seen)["id"]) for _ in range(n)}


# --- choose: which of the matching articles is shown -----------------------------------------------------------

class TestChoose:
    def test_picks_only_among_those_close_to_the_best(self):
        worker = make_worker()
        matches = [vote(1, 0.80), vote(2, 0.78), vote(3, 0.60)]  # default margin is 0.05
        assert picks(worker, matches, seen=[]) == {1, 2}

    def test_a_single_match_is_always_chosen(self):
        assert picks(make_worker(), [vote(7, 0.5)], seen=[]) == {7}

    def test_the_margin_is_a_setting(self):
        matches = [vote(1, 0.80), vote(2, 0.60)]
        assert picks(make_worker(MATCH_MARGIN="0.30"), matches, []) == {1, 2}
        assert picks(make_worker(MATCH_MARGIN="0.01"), matches, []) == {1}

    def test_skips_articles_the_reader_has_seen(self):
        matches = [vote(1, 0.80), vote(2, 0.79), vote(3, 0.78)]
        assert picks(make_worker(), matches, seen=[1, 3]) == {2}

    def test_falls_back_to_a_less_close_unseen_article_before_repeating(self):
        matches = [vote(1, 0.80), vote(2, 0.79), vote(3, 0.60)]
        assert picks(make_worker(), matches, seen=[1, 2]) == {3}

    def test_when_everything_was_seen_it_repeats_but_never_the_one_shown_last(self):
        matches = [vote(1, 0.80), vote(2, 0.79), vote(3, 0.78)]
        assert picks(make_worker(), matches, seen=[1, 2, 3]) == {1, 2}  # 3 was the last one shown
        assert picks(make_worker(), matches, seen=[3, 2, 1]) == {2, 3}

    def test_when_the_only_match_was_seen_it_is_shown_again(self):
        assert picks(make_worker(), [vote(5, 0.7)], seen=[5]) == {5}

    def test_seen_ids_may_arrive_as_numbers_while_match_ids_are_strings(self):
        assert picks(make_worker(), [vote("1", 0.8), vote("2", 0.79)], seen=[1]) == {2}

    def test_a_better_score_is_more_likely_to_be_chosen(self):
        worker = make_worker()
        matches = [vote(1, 0.80), vote(2, 0.76)]
        random.seed(7)
        counts = {1: 0, 2: 0}
        for _ in range(4000):
            counts[int(worker.choose(matches, [])["id"])] += 1
        assert counts[1] > counts[2] > 0  # the weaker one is still possible

    def test_weights_are_never_zero_so_random_choices_cannot_fail(self):
        worker = make_worker()
        captured = {}

        def spy(population, weights, k):
            captured["weights"] = weights
            return [population[0]]

        with mock.patch.object(entry.random, "choices", spy):
            worker.choose([vote(1, 0.8), vote(2, 0.75)], [])  # the second sits exactly on the floor
        assert all(w > 0 for w in captured["weights"])
        assert captured["weights"][0] > captured["weights"][1]


def test_setting_reads_numbers_from_the_environment_and_falls_back():
    worker = make_worker(MATCH_POOL="12")
    assert worker.setting("MATCH_POOL", "8") == 12
    assert worker.setting("MATCH_MARGIN", "0.05") == 0.05


# --- /api/match ------------------------------------------------------------------------------------------------

class TestMatch:
    def test_returns_the_best_article_with_a_side_rail(self):
        nearby = [{"id": "9", "metadata": {"title": "Near", "source": "wikinews", "year": 2011}},
                  {"id": "1", "metadata": {"title": "Itself"}}]
        worker = make_worker(matches=[vote(1, 0.8)], nearby=nearby)
        res = call(worker, "POST", "/api/match", {"comment": "I love bees", "seen": []})
        assert res.status == 200
        body = res.json()
        assert body["id"] == 1
        # The rail never lists the article itself.
        assert body["rail"] == {"nearby": [{"id": 9, "source": "wikinews", "title": "Near", "publishedAt": "2011-01-01"}]}
        assert res.headers["cache-control"] == "no-store"

    def test_embeds_the_comment_and_asks_for_the_configured_pool_size(self):
        worker = make_worker(matches=[vote(1, 0.8)], MATCH_POOL="5")
        call(worker, "POST", "/api/match", {"comment": "  hello there  "})
        assert worker.env.AI.texts == ["hello there"]
        vector, opts = worker.env.VECTORS.queries[0]
        assert vector == [0.25] * 4 and opts == {"topK": 5}

    def test_a_long_comment_is_cut_before_it_is_embedded(self):
        worker = make_worker(matches=[vote(1, 0.8)])
        call(worker, "POST", "/api/match", {"comment": "x" * 5000})
        assert len(worker.env.AI.texts[0]) == entry.MAX_COMMENT_CHARS

    @pytest.mark.parametrize("body", [{}, {"comment": ""}, {"comment": "   \n"}, None])
    def test_an_empty_comment_is_a_bad_request(self, body):
        res = call(make_worker(), "POST", "/api/match", body)
        assert (res.status, res.json()) == (400, {"error": "bad_request"})

    def test_a_body_that_is_not_json_is_a_bad_request(self):
        res = call(make_worker(), "POST", "/api/match", bad_json=True)
        assert res.status == 400

    def test_a_seen_list_that_is_not_numbers_is_a_bad_request(self):
        res = call(make_worker(), "POST", "/api/match", {"comment": "hi", "seen": ["abc"]})
        assert res.status == 400

    def test_nothing_found_is_no_match(self):
        res = call(make_worker(matches=[]), "POST", "/api/match", {"comment": "zzz"})
        assert (res.status, res.json()) == (404, {"error": "no_match"})

    def test_a_best_score_under_the_threshold_is_no_match(self):
        worker = make_worker(matches=[vote(1, 0.39)])
        assert call(worker, "POST", "/api/match", {"comment": "zzz"}).status == 404
        assert call(make_worker(matches=[vote(1, 0.39)], MATCH_THRESHOLD="0.3"), "POST", "/api/match",
                    {"comment": "zzz"}).status == 200

    def test_a_score_exactly_at_the_threshold_is_a_match(self):
        assert call(make_worker(matches=[vote(1, 0.40)]), "POST", "/api/match", {"comment": "hi"}).status == 200

    def test_the_threshold_judges_the_best_score_only(self):
        # Weak runners-up do not turn a good match into "no match".
        worker = make_worker(matches=[vote(1, 0.9), vote(2, 0.1)])
        assert call(worker, "POST", "/api/match", {"comment": "hi"}).json()["id"] == 1

    def test_runners_up_far_below_the_best_are_never_shown(self):
        worker = make_worker(matches=[vote(1, 0.90), vote(2, 0.89), vote(3, 0.60)])  # wide margin default is 0.15
        random.seed(3)
        ids = {call(worker, "POST", "/api/match", {"comment": "hi", "seen": [1, 2]}).json()["id"] for _ in range(40)}
        assert 3 not in ids  # everything left was seen, so it repeats within the pool rather than reaching for #3

    def test_only_the_most_recent_seen_ids_count(self):
        worker = make_worker(matches=[vote(1, 0.8), vote(2, 0.79)])
        old_seen = [2] + [1000 + i for i in range(entry.MAX_SEEN)]  # 2 is older than the newest 100
        random.seed(5)
        ids = {call(worker, "POST", "/api/match", {"comment": "hi", "seen": old_seen}).json()["id"] for _ in range(60)}
        assert ids == {1, 2}

    def test_the_comment_is_never_echoed_back_or_stored(self):
        worker = make_worker(matches=[vote(1, 0.8)])
        secret = "my private opinion about my neighbour"
        res = call(worker, "POST", "/api/match", {"comment": secret})
        assert secret not in res.body
        assert secret not in json.dumps(worker.env.VECTORS.queries)  # only the vector went to Vectorize

    def test_a_match_whose_article_is_missing_from_storage_is_not_found(self):
        worker = make_worker(matches=[vote(1, 0.8)], articles={})
        res = call(worker, "POST", "/api/match", {"comment": "hi"})
        assert (res.status, res.json()) == (404, {"error": "not_found"})


# --- the optional judge ----------------------------------------------------------------------------------------

class FakeJudge:
    """TypeSafe's endpoint: `scores` maps an article title to one number (all five answers) or a dict of answers; a missing title fails."""

    def __init__(self, scores, status=200, delay=0.0):
        self.scores, self.status, self.delay, self.calls = scores, status, delay, []

    async def __call__(self, url, method="GET", headers=None, body=None):
        payload = json.loads(body)
        self.calls.append((url, method, headers, payload))
        await asyncio.sleep(self.delay)
        title = payload["state"]["article"]["title"]
        if title not in self.scores:
            raise RuntimeError("network down")
        given = self.scores[title]
        values = given if isinstance(given, dict) else {k: given for k in entry.JUDGE_QUESTIONS}
        answers = {k: {"type": "noul", "noul": v} for k, v in values.items()}
        return types.SimpleNamespace(status=self.status, json=lambda: asyncio.sleep(0, {"answers": answers}))


def judged(id, score, title, opening="It begins like this."):
    return {"id": str(id), "score": score, "metadata": {"title": title, "opening": opening}}


JUDGE_ENV = dict(JUDGE="true", TYPESAFE_API_KEY="key")


class TestJudge:
    def match(self, worker, judge, seen=(), comment="my cat is smug"):
        with mock.patch.object(entry, "fetch", judge):
            return call(worker, "POST", "/api/match", {"comment": comment, "seen": list(seen)})

    def test_the_candidate_the_judge_likes_best_is_shown_even_if_its_cosine_is_lower(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B"), judged(3, 0.70, "C")]
        judge = FakeJudge({"A": 0.2, "B": 0.8, "C": 0.5})
        res = self.match(make_worker(matches, **JUDGE_ENV), judge)
        assert res.json()["id"] == 2

    def test_the_five_answers_are_averaged(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        subject_only = {"main_subject": 1, "bears_on": 1, "fitting_reply": 0, "more_than_topic": 0, "shows_the_point": 0}  # mean 0.4
        judge = FakeJudge({"A": subject_only, "B": 0.5})  # a topic match that does not read as a reply loses to a steady 0.5
        assert self.match(make_worker(matches, **JUDGE_ENV), judge).json()["id"] == 2

    def test_the_judge_decides_match_or_no_match_not_the_cosine(self):
        # A short reaction has a low cosine to everything; the judge still finds a fitting article.
        matches = [judged(1, 0.30, "A"), judged(2, 0.28, "B")]
        res = self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({"A": 0.4, "B": 0.8}), comment="thats boring")
        assert res.status == 200 and res.json()["id"] == 2

    def test_gibberish_with_a_high_cosine_but_a_low_judge_score_is_no_match(self):
        matches = [judged(1, 0.62, "A"), judged(2, 0.60, "B")]
        analytics = FakeAnalytics()
        res = self.match(make_worker(matches, analytics=analytics, **JUDGE_ENV), FakeJudge({"A": 0.05, "B": 0.1}), comment="asdkjh qwe")
        assert (res.status, res.json()) == (404, {"error": "no_match"})
        point = [p for p in analytics.points if p["blobs"][0] == "match"][0]
        assert point["blobs"][1:3] == ["no_match", "judge_low"]

    def test_the_floor_is_the_judge_min_setting(self):
        matches = [judged(1, 0.5, "A"), judged(2, 0.5, "B")]
        judge = FakeJudge({"A": 0.3, "B": 0.3})
        assert self.match(make_worker(matches, JUDGE_MIN="0.5", **JUDGE_ENV), judge).status == 404
        assert self.match(make_worker(matches, JUDGE_MIN="0.25", **JUDGE_ENV), judge).status == 200

    def test_if_the_judge_fails_the_cosine_cutoff_applies_again(self):
        matches = [judged(1, 0.30, "A"), judged(2, 0.28, "B")]
        assert self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({})).status == 404
        assert self.match(make_worker([judged(1, 0.5, "A")], **JUDGE_ENV), FakeJudge({})).status == 200

    def test_a_single_candidate_is_judged_too(self):
        res = self.match(make_worker([judged(1, 0.9, "A")], **JUDGE_ENV), FakeJudge({"A": 0.05}))
        assert res.status == 404

    def test_a_tie_goes_to_the_higher_cosine(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        judge = FakeJudge({"A": 0.5, "B": 0.5})
        assert self.match(make_worker(matches, **JUDGE_ENV), judge).json()["id"] == 1

    def test_the_request_has_the_comment_the_opening_and_the_key_and_asks_the_benchmark_questions(self):
        matches = [judged(1, 0.80, "A", "Opening A"), judged(2, 0.75, "B")]
        judge = FakeJudge({"A": 0.5, "B": 0.5})
        worker = make_worker(matches, **JUDGE_ENV)
        self.match(worker, judge)
        url, method, headers, payload = judge.calls[0]
        assert (url, method) == (entry.JUDGE_URL, "POST")
        assert headers["authorization"] == "Bearer key"
        assert payload["state"] == {"comment": "my cat is smug", "article": {"title": "A", "opening": "Opening A"}}
        assert payload["model"] == entry.JUDGE_MODEL
        assert worker.env.VECTORS.queries[0][1] == {"topK": 8, "returnMetadata": "all"}

    def test_the_questions_match_the_benchmark(self):
        from benchmark.judge_variants import LIVE_QUESTIONS

        assert entry.JUDGE_QUESTIONS == {k: v.model_dump() for k, v in LIVE_QUESTIONS.items()}
        assert len(entry.JUDGE_QUESTIONS) == 5

    def test_seen_articles_are_not_shown_again(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B"), judged(3, 0.70, "C")]
        judge = FakeJudge({"A": 0.9, "B": 0.2, "C": 0.4})
        res = self.match(make_worker(matches, **JUDGE_ENV), judge, seen=[1])
        assert res.json()["id"] == 3 and len(judge.calls) == 3  # the seen one is judged too, but an unseen good one wins

    def test_when_no_unseen_candidate_is_good_enough_the_best_seen_one_is_repeated(self):
        # The reader has used up the good articles (for example by trying the same comment again): repeat, do not refuse.
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B"), judged(3, 0.70, "C")]
        judge = FakeJudge({"A": 0.9, "B": 0.8, "C": 0.05})
        res = self.match(make_worker(matches, **JUDGE_ENV), judge, seen=[2, 1])  # 1 was shown last
        assert res.status == 200 and res.json()["id"] == 2  # not the one shown last, and not the unseen one under the floor

    def test_a_single_good_seen_article_is_repeated_even_if_it_was_shown_last(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        res = self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({"A": 0.9, "B": 0.05}), seen=[1])
        assert res.status == 200 and res.json()["id"] == 1

    def test_an_unseen_candidate_under_the_floor_is_not_shown_when_a_good_seen_one_exists(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        res = self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({"A": 0.7, "B": 0.1}), seen=[1, 9])
        assert res.json()["id"] == 1

    def test_everything_seen_and_nothing_good_is_still_no_match(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        res = self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({"A": 0.05, "B": 0.1}), seen=[1, 2])
        assert res.status == 404

    def test_a_failed_call_drops_that_candidate_only(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        judge = FakeJudge({"B": 0.6})  # A raises
        assert self.match(make_worker(matches, **JUDGE_ENV), judge).json()["id"] == 2

    def test_if_every_call_fails_it_falls_back_to_the_cosine_pick(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.70, "B")]
        res = self.match(make_worker(matches, analytics=FakeAnalytics(), **JUDGE_ENV), FakeJudge({}))
        assert res.status == 200 and res.json()["id"] == 1

    def test_a_bad_status_counts_as_a_failure(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.70, "B")]
        res = self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({"A": 0, "B": 1}, status=500))
        assert res.json()["id"] == 1

    def test_a_slow_judge_is_cut_off_and_the_cosine_pick_is_used(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.70, "B")]
        worker = make_worker(matches, JUDGE_TIMEOUT="0.05", **JUDGE_ENV)
        assert self.match(worker, FakeJudge({"A": 0, "B": 1}, delay=0.5)).json()["id"] == 1

    def test_off_by_default_no_call_is_made_and_no_metadata_is_requested(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        worker = make_worker(matches)
        res = call(worker, "POST", "/api/match", {"comment": "hi"})  # FETCH raises if called
        assert res.status == 200 and worker.env.VECTORS.queries[0][1] == {"topK": 8}

    def test_the_switch_alone_is_not_enough_without_the_key(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        res = call(make_worker(matches, JUDGE="true"), "POST", "/api/match", {"comment": "hi"})
        assert res.status == 200

    def test_candidates_without_an_opening_are_not_judged(self):
        matches = [{"id": "1", "score": 0.8, "metadata": {"title": "A"}}, {"id": "2", "score": 0.7}]
        res = self.match(make_worker(matches, **JUDGE_ENV), FakeJudge({}))
        assert res.status == 200 and res.json()["id"] == 1

    def test_usage_data_says_how_it_was_picked_and_never_holds_the_comment(self):
        matches = [judged(1, 0.80, "A"), judged(2, 0.75, "B")]
        analytics = FakeAnalytics()
        self.match(make_worker(matches, analytics=analytics, **JUDGE_ENV), FakeJudge({"A": 0.1, "B": 0.9}))
        point = [p for p in analytics.points if p["blobs"][0] == "match"][0]
        assert point["blobs"][1:3] == ["matched", "judged"] and "smug" not in json.dumps(analytics.points)


# --- the other routes ------------------------------------------------------------------------------------------

class TestRoutes:
    @pytest.mark.parametrize("setting, expected", [
        (None, True), ("true", True), ("TRUE", True), ("yes", True), ("1", True),
        ("false", False), (" False ", False), ("0", False), ("no", False), ("off", False),
    ])
    def test_config_reports_gentle_only(self, setting, expected):
        worker = make_worker(**({} if setting is None else {"GENTLE_ONLY": setting}))
        res = call(worker, "GET", "/api/config")
        assert res.status == 200 and res.json() == {"gentleOnly": expected}

    def test_config_is_get_only(self):
        assert call(make_worker(), "POST", "/api/config").status == 404

    def test_a_trailing_slash_is_fine(self):
        assert call(make_worker(), "GET", "/api/config/").status == 200

    def test_unknown_paths_are_not_found(self):
        res = call(make_worker(), "GET", "/api/nothing")
        assert (res.status, res.json()) == (404, {"error": "not_found"})

    def test_match_is_post_only(self):
        assert call(make_worker(), "GET", "/api/match").status == 404

    def test_an_article_by_id(self):
        worker = make_worker(articles={"articles/12.json": json.dumps({"id": 12, "title": "Twelve"})})
        res = call(worker, "GET", "/api/articles/12")
        assert res.status == 200
        assert res.json()["title"] == "Twelve" and res.json()["rail"] == {"nearby": []}

    @pytest.mark.parametrize("tail", ["abc", "12abc", "-1", "1.5", "../meta/wellknown"])
    def test_an_article_id_must_be_a_plain_number(self, tail):
        res = call(make_worker(articles={"articles/12.json": "{}"}), "GET", f"/api/articles/{tail}")
        assert res.status == 404

    def test_an_unknown_article_is_not_found(self):
        assert call(make_worker(articles={}), "GET", "/api/articles/12").status == 404

    def test_random_returns_a_stored_article(self):
        worker = make_worker(articles={f"articles/{i}.json": json.dumps({"id": i}) for i in (3, 40, 500)})
        random.seed(2)
        ids = {call(worker, "GET", "/api/articles/random").json()["id"] for _ in range(60)}
        assert ids <= {3, 40, 500} and len(ids) > 1

    def test_random_with_an_empty_bucket_is_no_match(self):
        res = call(make_worker(articles={}), "GET", "/api/articles/random")
        assert (res.status, res.json()) == (404, {"error": "no_match"})

    def test_well_known_picks_from_the_curated_list(self):
        worker = make_worker(articles={"meta/wellknown.json": "[5, 6]", "articles/5.json": '{"id": 5}',
                                       "articles/6.json": '{"id": 6}', "articles/7.json": '{"id": 7}'})
        ids = {call(worker, "GET", "/api/articles/well-known").json()["id"] for _ in range(60)}
        assert ids == {5, 6}

    @pytest.mark.parametrize("listing", [None, "[]"])
    def test_well_known_falls_back_to_random_without_a_list(self, listing):
        articles = {"articles/7.json": '{"id": 7}'}
        if listing is not None:
            articles["meta/wellknown.json"] = listing
        res = call(make_worker(articles=articles), "GET", "/api/articles/well-known")
        assert res.status == 200 and res.json()["id"] == 7

    def test_a_crash_is_a_503_that_names_the_error_type_but_nothing_else(self):
        worker = make_worker(matches=[vote(1, 0.8)])

        async def boom(text):
            raise KeyError("the reader's secret comment")

        worker.embed = boom
        res = call(worker, "POST", "/api/match", {"comment": "the reader's secret comment"})
        assert res.status == 503
        assert res.json() == {"error": "server_error", "type": "KeyError"}
        assert "secret" not in res.body


# --- usage data (Analytics Engine) ------------------------------------------------------------------------------

def events(analytics):
    """(event, outcome, detail, article id) of every data point written."""
    return [tuple(p["blobs"]) for p in analytics.points]


class TestUsageData:
    def test_a_match_records_the_outcome_the_scores_and_the_article(self):
        stats = FakeAnalytics()
        worker = make_worker(matches=[vote(7, 0.8), vote(8, 0.5)], analytics=stats)
        call(worker, "POST", "/api/match", {"comment": "bees", "seen": [1, 2, 3]})
        match, article = stats.points
        assert match["blobs"] == ["match", "matched", "", "7"]
        assert match["doubles"] == [0.8, 1.0, 3.0]  # best score, candidates within the wide margin, stories seen
        assert article["blobs"] == ["article", "ok", "match", "7"]
        assert match["indexes"] == ["match"]

    def test_no_match_records_the_best_score_that_fell_short(self):
        stats = FakeAnalytics()
        call(make_worker(matches=[vote(1, 0.3)], analytics=stats), "POST", "/api/match", {"comment": "zzz"})
        assert events(stats) == [("match", "no_match", "", "")]
        assert stats.points[0]["doubles"][0] == 0.3

    def test_no_match_with_no_candidates_marks_the_score_as_not_applicable(self):
        stats = FakeAnalytics()
        call(make_worker(matches=[], analytics=stats), "POST", "/api/match", {"comment": "zzz"})
        assert stats.points[0]["doubles"][0] == entry.NO_NUMBER

    def test_bad_requests_are_counted(self):
        stats = FakeAnalytics()
        worker = make_worker(analytics=stats)
        call(worker, "POST", "/api/match", {"comment": ""})
        call(worker, "POST", "/api/match", bad_json=True)
        assert events(stats) == [("match", "bad_request", "", "")] * 2

    @pytest.mark.parametrize("path, via", [("/api/articles/12", "id"), ("/api/articles/random", "random"),
                                           ("/api/articles/well-known", "well-known")])
    def test_each_way_of_reaching_an_article_is_labelled(self, path, via):
        stats = FakeAnalytics()
        call(make_worker(articles={"articles/12.json": '{"id": 12}'}, analytics=stats), "GET", path)
        assert events(stats) == [("article", "ok", via, "12")]

    def test_a_missing_article_is_counted(self):
        stats = FakeAnalytics()
        call(make_worker(articles={}, analytics=stats), "GET", "/api/articles/5")
        assert events(stats) == [("article", "not_found", "id", "5")]

    def test_a_crash_records_only_the_error_type(self):
        stats = FakeAnalytics()
        worker = make_worker(matches=[vote(1, 0.8)], analytics=stats)

        async def boom(text):
            raise KeyError("the reader's secret comment")

        worker.embed = boom
        call(worker, "POST", "/api/match", {"comment": "the reader's secret comment"})
        assert events(stats) == [("error", "server_error", "KeyError", "")]

    def test_the_comment_never_reaches_the_usage_data(self):
        stats = FakeAnalytics()
        secret = "my private opinion about my neighbour"
        worker = make_worker(matches=[vote(1, 0.8), vote(2, 0.78)], analytics=stats)
        call(worker, "POST", "/api/match", {"comment": secret, "seen": []})
        call(make_worker(matches=[vote(1, 0.1)], analytics=stats), "POST", "/api/match", {"comment": secret})
        assert stats.points
        text = json.dumps(stats.points).lower()
        assert "private" not in text and "neighbour" not in text and secret not in text

    def test_every_data_point_has_the_same_shape(self):
        stats = FakeAnalytics()
        worker = make_worker(matches=[vote(1, 0.8)], analytics=stats)
        call(worker, "POST", "/api/match", {"comment": "bees"})
        call(worker, "GET", "/api/articles/1")
        call(worker, "POST", "/api/match", {"comment": ""})
        for point in stats.points:
            assert len(point["blobs"]) == 4 and all(isinstance(b, str) for b in point["blobs"])
            assert len(point["doubles"]) == 3 and all(isinstance(d, float) for d in point["doubles"])
            assert len(point["indexes"]) == 1

    def test_a_failing_analytics_binding_never_breaks_a_request(self):
        worker = make_worker(matches=[vote(1, 0.8)], analytics=FakeAnalytics(fail=True))
        assert call(worker, "POST", "/api/match", {"comment": "bees"}).status == 200

    def test_a_worker_without_the_binding_still_works(self):
        worker = make_worker(matches=[vote(1, 0.8)])
        assert not hasattr(worker.env, "ANALYTICS")
        assert call(worker, "POST", "/api/match", {"comment": "bees"}).status == 200

    def test_the_dataset_is_declared_in_the_worker_config(self):
        config = (ENTRY.parent.parent / "wrangler.jsonc").read_text()
        assert '"binding": "ANALYTICS"' in config and '"dataset": "the_reply"' in config


# --- pieces ----------------------------------------------------------------------------------------------------

class TestPieces:
    def test_the_rail_is_added_without_touching_the_stored_text(self):
        stored = '{"id": 1,  "title": "A  \\"quoted\\" title", "bodyHtml": "<p>{x}</p>"}'
        worker = make_worker(articles={"articles/1.json": stored})
        res = run(worker.article_response(1))
        assert res.body == stored[:-1] + ',"rail":{"nearby": []}}'  # spliced in as text, not parsed and re-dumped
        assert res.json()["title"] == 'A  "quoted" title'

    def test_the_rail_asks_for_one_extra_result_and_returns_at_most_three(self):
        nearby = [{"id": str(i), "metadata": {"title": f"T{i}"}} for i in (2, 3, 4, 5, 6)]
        worker = make_worker(nearby=nearby)
        items = run(worker.nearby(1))
        assert [i["id"] for i in items] == [2, 3, 4]
        assert worker.env.VECTORS.by_id_queries[0][1]["topK"] == entry.NEARBY + 1

    def test_rail_items_without_metadata_still_work(self):
        worker = make_worker(nearby=[{"id": "2"}, {"id": "3", "metadata": None}])
        assert run(worker.nearby(1)) == [
            {"id": 2, "source": "", "title": "", "publishedAt": None},
            {"id": 3, "source": "", "title": "", "publishedAt": None},
        ]

    def test_a_failing_vectorize_only_empties_the_rail(self):
        worker = make_worker(articles={"articles/1.json": '{"id": 1}'}, fail_nearby=True)
        assert run(worker.nearby(1)) == []
        assert run(worker.article_response(1)).status == 200

    def test_random_id_wraps_round_to_the_first_article(self):
        # R2 lists keys as text, so "articles/30000" sorts after "articles/1.json" and "articles/2.json".
        worker = make_worker(articles={"articles/1.json": "{}", "articles/2.json": "{}"})
        with mock.patch.object(entry.random, "randint", return_value=entry.MAX_ID):
            assert run(worker.random_id()) == 1

    def test_random_id_of_an_empty_bucket_is_none(self):
        assert run(make_worker(articles={}).random_id()) is None

    def test_random_id_ignores_other_folders(self):
        worker = make_worker(articles={"meta/wellknown.json": "[]", "articles/4.json": "{}"})
        assert run(worker.random_id()) == 4

    def test_json_responses_are_never_cached(self):
        res = entry.json_response({"a": 1}, 201)
        assert res.status == 201 and res.headers["cache-control"] == "no-store"
        assert res.headers["content-type"] == "application/json"

    def test_py_converts_javascript_values_and_passes_python_through(self):
        proxy = types.SimpleNamespace(to_py=lambda: {"converted": True})
        assert entry.py(proxy) == {"converted": True}
        assert entry.py({"plain": 1}) == {"plain": 1}


def test_the_worker_files_agree_with_the_local_api_about_the_vector_model():
    from api import articles
    assert articles.EMBED_MODEL == entry.MODEL and articles.EMBED_POOLING == entry.POOLING
