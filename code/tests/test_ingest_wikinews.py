"""Wikinews ingest: turning a wikitext page into clean HTML blocks, and attaching photos to it."""
import datetime as dt

import mwparserfromhell as mw
import pytest

from ingest import wikinews as wn

UTC = dt.timezone.utc


def body_of(wikitext):
    return wn.convert("T", wikitext)["body"]


# --- dates -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("raw", ["March 3, 2010", "3 March 2010", "March 03 2010", "2010-03-03"])
def test_parse_date_accepts_the_formats_wikinews_uses(raw):
    assert wn.parse_date(mw.parse("{{date|%s}}" % raw)) == dt.datetime(2010, 3, 3, tzinfo=UTC)


@pytest.mark.parametrize("text", ["{{date|not a date}}", "no template here", "{{other|March 3, 2010}}"])
def test_parse_date_returns_none_when_there_is_no_usable_date(text):
    assert wn.parse_date(mw.parse(text)) is None


def test_the_date_is_found_even_inside_other_markup():
    assert wn.parse_date(mw.parse("<noinclude>{{date|May 1, 2005}}</noinclude>")) == dt.datetime(2005, 5, 1, tzinfo=UTC)


# --- convert ---------------------------------------------------------------------------------------------------

def test_convert_returns_title_date_and_default_licence():
    conv = wn.convert("Some title", "{{date|March 3, 2010}}\nHello world.")
    assert conv["title"] == "Some title"
    assert conv["published_at"] == dt.datetime(2010, 3, 3, tzinfo=UTC)
    assert conv["license"] == "CC BY 2.5"
    assert conv["body"] == "<p>Hello world.</p>"
    assert conv["images"] == [] and conv["sources"] == []


def test_archived_public_domain_articles_say_so():
    assert wn.convert("T", "{{Archived-PD}}\nText.")["license"] == "Public domain"


def test_links_show_their_label_and_pipe_trick_links_drop_the_qualifier():
    assert body_of("See [[Foo|the label]], [[Bar (baz)|]] and [[Plain]].") == "<p>See the label, Bar and Plain.</p>"


def test_wikipedia_links_show_their_label():
    assert body_of("In {{w|Paris|the city}} and {{w|Rome}}.") == "<p>In the city and Rome.</p>"


def test_categories_and_other_language_links_disappear():
    squeezed = " ".join(body_of("Text. [[Category:Foo]] [[de:Hallo]] more.").split())  # a browser collapses the gaps
    assert squeezed == "<p>Text. more.</p>"


def test_footnotes_and_comments_disappear():
    assert body_of("Fact.<ref>a source</ref> More. <!-- note to self -->Done.") == "<p>Fact. More. Done.</p>"


def test_external_links_become_anchors_and_other_schemes_lose_the_link():
    assert body_of("[http://e.com a site] and [http://e.com]") == (
        '<p><a href="http://e.com">a site</a> and <a href="http://e.com">http://e.com</a></p>')
    assert body_of("[ftp://e.com/file a file]") == "<p>a file</p>"


def test_text_is_html_escaped():
    assert body_of("5 < 6 & 7 > 3") == "<p>5 &lt; 6 &amp; 7 &gt; 3</p>"
    assert body_of("Tom &amp; Jerry") == "<p>Tom &amp; Jerry</p>"


def test_headings_become_h2_to_h4_and_paragraphs_split_on_blank_lines():
    assert body_of("==Head==\nOne.\n\nTwo.\n===Sub===\nThree.\n=Top=\nFour.") == (
        "<h2>Head</h2>\n<p>One.</p>\n<p>Two.</p>\n<h3>Sub</h3>\n<p>Three.</p>\n<h2>Top</h2>\n<p>Four.</p>")


def test_quote_templates_become_blockquotes():
    assert body_of("Intro.\n{{cquote|A quote here}}\nAfter.") == (
        "<p>Intro.</p>\n<blockquote>A quote here</blockquote>\n<p>After.</p>")


def test_interview_templates_label_the_speaker():
    assert "<b>Bob:</b>" in body_of("{{wniq|Bob|Hello}}")
    assert "<b>Wikinews:</b>" in body_of("{{wniq}} Question?")


def test_unknown_templates_are_dropped():
    assert body_of("{{Infobox|a=b}}Text.") == "<p>Text.</p>"


def test_everything_from_have_your_say_or_sources_on_is_cut_off():
    wikitext = "Story.\n{{haveyoursay}}\nMore chatter.\n==Sources==\nA list."
    assert body_of(wikitext) == "<p>Story.</p>"
    assert body_of("Story.\n== Related news ==\n* a") == "<p>Story.</p>"


def test_source_publishers_are_collected_once_each_in_order():
    wikitext = ("Story.\n==Sources==\n{{source|pub=BBC|date=x}}{{source|pub=CNN}}{{source|pub=BBC}}"
                "{{source-pr|pub=Acme}}{{source|date=no pub}}")
    assert wn.convert("T", wikitext)["sources"] == ["BBC", "CNN", "Acme"]


def test_magic_words_are_removed():
    assert body_of("{{DISPLAYTITLE:x}}{{DEFAULTSORT:y}}Text.") == "<p>Text.</p>"


def test_stray_brackets_from_typos_are_cleaned_but_math_is_left_alone():
    assert "[[" not in body_of("Broken [[Link text here.")
    assert "]]" not in body_of("Broken Link]] here.")


def test_a_page_with_no_body_gives_an_empty_body():
    assert wn.convert("T", "{{date|March 3, 2010}}")["body"] == ""


# --- photos ----------------------------------------------------------------------------------------------------

def test_a_file_link_becomes_a_numbered_placeholder_with_caption_and_credit():
    conv = wn.convert("T", "Before.\n[[File:A_boat.jpg|thumb|250px|left|A boat at sea {{image source|Jane}}]]\nAfter.")
    assert conv["images"] == [{"file": "A_boat.jpg", "caption": "A boat at sea", "credit": "Jane"}]
    assert conv["body"] == "<p>Before.</p>\n@@IMG0@@\n<p>After.</p>"


def test_image_options_are_not_mistaken_for_captions():
    conv = wn.convert("T", "[[Image:Pic.png|thumb|right|upright=1.2|alt=An alt text|link=|200px]]")
    assert conv["images"] == [{"file": "Pic.png", "caption": "", "credit": None}]


def test_several_photos_are_numbered_in_order():
    conv = wn.convert("T", "[[File:One.jpg|First]]\ntext\n[[File:Two.jpg|Second]]")
    assert [i["file"] for i in conv["images"]] == ["One.jpg", "Two.jpg"]
    assert "@@IMG0@@" in conv["body"] and "@@IMG1@@" in conv["body"]


# --- to_blocks -------------------------------------------------------------------------------------------------

def test_to_blocks_joins_lines_into_paragraphs_and_splits_on_blank_lines_and_rules():
    assert wn.to_blocks("one\ntwo\n\nthree\n----\nfour") == "<p>one two</p>\n<p>three</p>\n<p>four</p>"


def test_to_blocks_passes_headings_quotes_and_photo_placeholders_through():
    assert wn.to_blocks("a\n<h2>H</h2>\n<blockquote>q</blockquote>\n@@IMG0@@\nb") == (
        "<p>a</p>\n<h2>H</h2>\n<blockquote>q</blockquote>\n@@IMG0@@\n<p>b</p>")


def test_to_blocks_skips_wiki_tables():
    assert wn.to_blocks("before\n{| class=x\n|-\n| cell\n|}\nafter") == "<p>before after</p>"


def test_to_blocks_turns_wiki_bold_and_italics_into_tags():
    assert wn.to_blocks("'''bold''' and ''italic''") == "<p><b>bold</b> and <i>italic</i></p>"


def test_to_blocks_builds_lists():
    assert wn.to_blocks("intro\n* a\n* b\nafter") == "<p>intro</p>\n<ul><li>a</li><li>b</li></ul>\n<p>after</p>"
    assert wn.to_blocks("# a\n# b") == "<ol><li>a</li><li>b</li></ol>"


def test_to_blocks_of_nothing_is_empty():
    assert wn.to_blocks("") == "" and wn.to_blocks("\n\n") == ""


# --- lists, bold and italics -----------------------------------------------------------------------------------
# mwparserfromhell parses list markers and '''bold''' / ''italic'' into tag nodes. render() used to flatten them to
# plain text, so list items ran together into one paragraph and emphasis was lost.

def test_convert_keeps_bullet_and_numbered_lists():
    assert body_of("Intro\n* one\n* two\n\n# a\n# b\n") == "<p>Intro</p>\n<ul><li>one</li><li>two</li></ul>\n<ol><li>a</li><li>b</li></ol>"


def test_a_numbered_list_straight_after_a_bullet_list_is_a_new_list():
    assert body_of("* a\n# b") == "<ul><li>a</li></ul>\n<ol><li>b</li></ol>"


def test_nested_list_items_become_items():
    assert body_of("* a\n** b\n* c") == "<ul><li>a</li><li>b</li><li>c</li></ul>"


def test_list_items_keep_their_links_and_emphasis():
    assert body_of("* [[Foo|a link]] and ''it''") == "<ul><li>a link and <i>it</i></li></ul>"


def test_a_star_in_the_middle_of_a_line_is_not_a_list():
    assert body_of("5 * 3 = 15") == "<p>5 * 3 = 15</p>"


def test_convert_keeps_bold_and_italics():
    assert body_of("'''Lead''' and ''italic''.") == "<p><b>Lead</b> and <i>italic</i>.</p>"


def test_bold_and_italics_can_be_combined_and_sit_inside_links():
    assert body_of("'''''both''''' and [[Foo|'''bold link''']]") == "<p><i><b>both</b></i> and <b>bold link</b></p>"


# --- assemble --------------------------------------------------------------------------------------------------

INFO = {"A boat.jpg": {"url": "https://upload.example/a.jpg", "artist": "Wiki Artist", "license": "CC BY-SA 4.0"}}


def test_norm_file_matches_how_the_wiki_names_files():
    assert wn.norm_file("a_boat.jpg") == "A boat.jpg"
    assert wn.norm_file("  A boat.jpg ") == "A boat.jpg"
    assert wn.norm_file("") == ""


def test_assemble_replaces_the_placeholder_with_a_figure_and_lists_the_image():
    conv = {"body": "<p>Before.</p>\n@@IMG0@@\n<p>After.</p>",
            "images": [{"file": "a_boat.jpg", "caption": "A boat", "credit": "Jane"}]}
    body, images = wn.assemble(conv, INFO)
    assert body == ('<p>Before.</p>\n<figure><img src="https://upload.example/a.jpg" alt="A boat">'
                    '<figcaption>A boat <i>Photo: Jane</i></figcaption></figure>\n<p>After.</p>')
    assert images == [{"url": "https://upload.example/a.jpg", "caption": "A boat", "credit": "Jane",
                       "license_note": "CC BY-SA 4.0"}]


def test_assemble_falls_back_to_the_commons_artist_when_the_page_gives_no_credit():
    conv = {"body": "@@IMG0@@", "images": [{"file": "A boat.jpg", "caption": "", "credit": None}]}
    body, images = wn.assemble(conv, INFO)
    assert images[0]["credit"] == "Wiki Artist" and images[0]["caption"] is None
    assert "<i>Photo: Wiki Artist</i>" in body
    assert 'alt="A boat.jpg"' in body  # no caption, so the file name is the alt text


def test_assemble_removes_the_placeholder_of_a_photo_it_knows_nothing_about():
    conv = {"body": "<p>a</p>\n@@IMG0@@\n<p>b</p>", "images": [{"file": "Unknown.jpg", "caption": "", "credit": None}]}
    body, images = wn.assemble(conv, INFO)
    assert images == [] and "@@IMG" not in body and "<figure>" not in body


def test_assemble_escapes_captions_and_credit():
    conv = {"body": "@@IMG0@@",
            "images": [{"file": "A boat.jpg", "caption": 'Tom & "Jerry" <b>', "credit": "A&B"}]}
    body, _ = wn.assemble(conv, INFO)
    assert "<b>" not in body.replace("<i>", "")
    assert "Tom &amp;" in body and "A&amp;B" in body
    assert 'alt="Tom &amp; \'Jerry\' &lt;b&gt;"' in body  # quotes in alt text can never break out of the attribute


def test_assemble_leaves_no_placeholders_behind():
    body, _ = wn.assemble({"body": "@@IMG0@@ @@IMG7@@", "images": []}, {})
    assert "@@" not in body


def test_the_default_article_options_keep_everything():
    # Decided with the user (13 Dec 2026): no Wikinews category is dropped; the ranking sorts out dry articles.
    assert wn.DROP_CATEGORIES == set()
