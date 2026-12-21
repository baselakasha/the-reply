import numpy as np

from pipeline import daily


def article(url, title="A story", source="theconversation"):
    return ({"source": source, "url": url, "title": title, "author": "A", "published_at": "2026-12-20T09:00:00Z",
             "categories": ["Arts"], "body_html": "<p>x</p>", "body_text": "Words here.", "word_count": 2,
             "license": "CC BY-ND 4.0", "repost_note": None}, [{"url": "https://i/x.jpg", "license_note": "CC0"}])


def test_only_articles_that_are_not_live_or_rejected_are_new():
    found = [article("live"), article("rejected"), article("lost"), article("fresh"), article("fresh")]
    imported = {"live": 5, "rejected": 0, "lost": 9}  # 9 is no longer in the index
    assert [a["url"] for a, _ in daily.not_imported(found, imported, {5})] == ["lost", "fresh"]


def test_add_appends_light_articles_and_records_grim_ones():
    vectors, ids, meta, imported, files, rejected = daily.add(
        np.zeros((1, 4), dtype=np.float32), [7], [{"title": "old"}], {"old": 7},
        [article("a", "Cats"), article("b", "War")],
        is_grim=lambda a: a["title"] == "War", embed=lambda text: [1, 0, 0, 0])
    assert vectors.shape == (2, 4) and ids == [7, 8] and meta[1]["title"] == "Cats" and meta[1]["year"] == 2026
    assert imported == {"old": 7, "a": 8, "b": 0} and rejected == ["War"]
    assert files[8]["images"] == [{"url": "https://i/x.jpg", "caption": None, "credit": None, "licenseNote": "CC0"}]


def test_a_failed_judge_leaves_the_article_for_next_time():
    def broken(_):
        raise RuntimeError("down")

    vectors, ids, _, imported, files, _ = daily.add(
        np.zeros((0, 4), dtype=np.float32), [], [], {}, [article("a")], broken, lambda t: [0, 0, 0, 0])
    assert (len(vectors), ids, imported, files) == (0, [], {}, {})
