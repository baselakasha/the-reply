"""Global Voices ingest: turning a WordPress API post into a clean article plus its photos."""
import datetime as dt

import pytest

from ingest import globalvoices as gv

BODY = " ".join(f"word{i}" for i in range(100))  # comfortably over MIN_WORDS

CATS = {
    1: {"name": "English", "parent": 0},        # noise: dropped
    2: {"name": "Environment", "parent": 0},
    3: {"name": "Portuguese", "parent": gv.LANGUAGE_PARENT},  # a language, not a topic: dropped
    4: {"name": "Peru", "parent": 0},
}


def make_post(content, **over):
    post = {
        "id": 5, "link": "https://globalvoices.org/x", "date_gmt": "2020-03-04T10:00:00",
        "title": {"rendered": "Fish &amp; <em>chips</em>"}, "categories": [1, 2, 3, 4],
        "content": {"rendered": content},
    }
    return {**post, **over}


def test_a_plain_post_becomes_an_article():
    article, images = gv.transform(make_post(f"<p>{BODY}</p>"), CATS)
    assert images == []
    assert article["source"] == "globalvoices"
    assert article["source_id"] == "5"
    assert article["url"] == "https://globalvoices.org/x"
    assert article["language"] == "en"
    assert article["title"] == "Fish & chips"  # entities decoded, tags removed
    assert article["published_at"] == dt.datetime(2020, 3, 4, 10, 0, tzinfo=dt.timezone.utc)
    assert article["word_count"] == 100
    assert article["body_text"] == BODY
    assert article["license"] == gv.LICENSE
    assert article["author"] is None and article["repost_note"] is None


def test_only_real_topic_categories_are_kept():
    article, _ = gv.transform(make_post(f"<p>{BODY}</p>"), CATS)
    assert article["categories"] == ["Environment", "Peru"]


def test_unknown_category_ids_are_ignored():
    article, _ = gv.transform(make_post(f"<p>{BODY}</p>", categories=[999, 2]), CATS)
    assert article["categories"] == ["Environment"]


def test_a_post_that_is_too_short_is_skipped():
    assert gv.transform(make_post("<p>too short</p>"), CATS) is None
    just_under = " ".join(["w"] * (gv.MIN_WORDS - 1))
    assert gv.transform(make_post(f"<p>{just_under}</p>"), CATS) is None
    exactly = " ".join(["w"] * gv.MIN_WORDS)
    assert gv.transform(make_post(f"<p>{exactly}</p>"), CATS) is not None


def test_scripts_and_embeds_never_reach_the_body():
    html = f"<p>{BODY}</p><script>steal()</script><iframe src='https://e.com'></iframe><style>p{{}}</style>"
    article, _ = gv.transform(make_post(html), CATS)
    for bad in ("script", "steal", "iframe", "style"):
        assert bad not in article["body_html"]


def test_the_spotlight_series_blurb_is_removed_and_becomes_a_category():
    blurb = "<p>This story is part of our Spotlight series, “Rivers of Peru”. Support this coverage by donating here.</p>"
    article, _ = gv.transform(make_post(blurb + f"<p>{BODY}</p>"), CATS)
    assert "Support this coverage" not in article["body_text"]
    assert "Spotlight series" not in article["body_text"]
    assert article["categories"][-1] == "Spotlight: Rivers of Peru"
    assert article["word_count"] == 100


def test_a_stray_donation_line_further_down_is_removed():
    html = f"<p>{BODY}</p><p>You can support this coverage by donating here.</p>"
    article, _ = gv.transform(make_post(html), CATS)
    assert "donating" not in article["body_text"]


def test_a_long_paragraph_that_merely_mentions_donating_is_kept():
    # Only short paragraphs (under 90 words near the top, under 40 further down) are treated as donation blurbs.
    long_paragraph = "You can donate here. " + " ".join(["filler"] * 120)
    article, _ = gv.transform(make_post(f"<p>{BODY}</p><p>{long_paragraph}</p>"), CATS)
    assert "filler" in article["body_text"]


def test_a_repost_is_noted_and_its_licence_flagged():
    note = "This post was originally published on Example News."
    article, _ = gv.transform(make_post(f"<p>{note}</p><p>{BODY}</p>"), CATS)
    assert article["repost_note"] == note
    assert article["license"] == gv.LICENSE_REPOST
    assert note in article["body_text"]  # the attribution stays visible in the story


def test_the_author_is_read_from_the_intro():
    intro = "<p>This story was written by Jane Doe, and published here.</p>"
    article, _ = gv.transform(make_post(intro + f"<p>{BODY}</p>"), CATS)
    assert article["author"] == "Jane Doe"


def test_a_captioned_photo_becomes_a_figure_with_credit_and_licence():
    photo = ('<div class="wp-caption"><img src="https://e.com/a.jpg" alt="a boat">'
             '<p class="wp-caption-text">A boat. Photo by Ana Ruiz, CC BY 2.0.</p></div>')
    article, images = gv.transform(make_post(f"<p>{BODY}</p>{photo}"), CATS)
    assert len(images) == 1
    img = images[0]
    assert img["url"] == "https://e.com/a.jpg"
    assert img["caption"] == "A boat. Photo by Ana Ruiz, CC BY 2.0."
    assert "Ana Ruiz" in img["credit"]
    assert img["license_note"] == "CC BY 2.0"
    assert '<figure><img src="https://e.com/a.jpg" alt="a boat">' in article["body_html"]
    assert "<figcaption>A boat." in article["body_html"]


def test_a_bare_image_is_kept_without_a_caption():
    article, images = gv.transform(make_post(f'<p>{BODY}</p><img src="https://e.com/b.jpg" alt="b">'), CATS)
    assert images == [{"url": "https://e.com/b.jpg", "caption": None, "credit": None, "license_note": None}]
    assert "<figcaption>" not in article["body_html"]


def test_an_image_wrapped_in_an_empty_link_is_unwrapped():
    html = f'<p>{BODY}</p><a href="https://e.com/full.jpg"><img src="https://e.com/b.jpg"></a>'
    article, images = gv.transform(make_post(html), CATS)
    assert len(images) == 1
    assert "full.jpg" not in article["body_html"]


def test_images_without_an_http_url_are_dropped():
    html = f'<p>{BODY}</p><img src="/relative.jpg"><img src="data:image/png;base64,AAAA"><img>'
    article, images = gv.transform(make_post(html), CATS)
    assert images == []
    assert "<img" not in article["body_html"]


def test_photo_text_does_not_count_towards_the_word_count():
    photo = '<div class="wp-caption"><img src="https://e.com/a.jpg"><p class="wp-caption-text">' + "caption " * 50 + "</p></div>"
    article, _ = gv.transform(make_post(f"<p>{BODY}</p>{photo}"), CATS)
    assert article["word_count"] == 100


@pytest.mark.parametrize("caption, credit_has, licence", [
    ("A crowd. Photo by Jane Doe, CC BY 2.0.", "Jane Doe", "CC BY 2.0"),
    ("Protesters gather. Image courtesy of the family. Used with permission.", "courtesy of the family", "Used with permission"),
    ("Just a description of the street.", None, None),
    ("", None, None),
])
def test_split_credit(caption, credit_has, licence):
    credit, lic = gv.split_credit(caption)
    if credit_has is None:
        assert credit is None
    else:
        assert credit_has in credit
    assert lic == licence


def test_split_credit_keeps_only_the_last_two_credit_sentences():
    credit, _ = gv.split_credit("Photo by A. Image by B. Source: C. Via D.")
    assert credit == "Source: C; Via D"


def test_the_excluded_categories_include_the_agreed_ones():
    # Decided with the user: these topics are never ingested.
    assert set(gv.EXCLUDE) == {"Quick Reads", "Politics", "Governance", "Digital Activism",
                               "Protest", "Freedom of Speech", "Censorship", "Elections"}
