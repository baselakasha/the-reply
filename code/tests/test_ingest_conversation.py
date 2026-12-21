from ingest import conversation as C

PIXEL = '<img src="https://counter.theconversation.com/content/1/count.gif" alt="The Conversation" width="1" height="1" />'
BODY = (
    "<p>Cats knock things over.</p><figure><img src='https://images.theconversation.com/x.jpg'>"
    "<figcaption>A cat</figcaption></figure><iframe src='https://example.com'></iframe>"
    "<p onclick='x()'>They mean it.</p><script>bad()</script>" + PIXEL
)


def feed(tmp_path, name, body=BODY):
    escaped = body.replace("&", "&amp;").replace("<", "&lt;")
    path = tmp_path / name
    path.write_text(
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        "<id>tag:theconversation.com,2011:article/1</id><title>Why cats do that</title>"
        "<published>2026-12-20T09:00:00Z</published>"
        '<link rel="alternate" href="https://theconversation.com/why-cats-do-that-1"/>'
        "<author><name>A. Writer, Lecturer, Some University</name></author><author><name>B. Writer</name></author>"
        f'<content type="html">{escaped}</content></entry></feed>'
    )
    return path


def test_keeps_the_words_and_the_counter_and_drops_photos_embeds_and_scripts(tmp_path):
    [a] = C.read_feeds([feed(tmp_path, "2026-12-21-au-arts.atom")])
    assert "Cats knock things over." in a["body_html"] and "They mean it." in a["body_html"]
    assert C.COUNTER in a["body_html"] and 'width="1"' in a["body_html"]
    for gone in ("images.theconversation.com", "figcaption", "iframe", "script", "bad()", "onclick"):
        assert gone not in a["body_html"]
    assert a["author"] == "A. Writer, Lecturer, Some University; B. Writer"
    assert (a["source_id"], a["license"], a["categories"]) == ("1", "CC BY-ND 4.0", ["Arts"])


def test_one_article_in_two_feeds_gets_both_categories(tmp_path):
    paths = [feed(tmp_path, "2026-12-21-au-arts.atom"), feed(tmp_path, "2026-12-21-uk.atom")]
    [a] = C.read_feeds(paths)
    assert a["categories"] == ["Arts", "General"]


def test_skips_the_us_and_europe_feeds_and_articles_without_the_counter(tmp_path):
    assert C.read_feeds([feed(tmp_path, "2026-12-21-us.atom"), feed(tmp_path, "2026-12-21-europe.atom")]) == []
    assert C.read_feeds([feed(tmp_path, "2026-12-21-au-arts.atom", "<p>No pixel.</p>")]) == []


def figure(licence_html, name="a"):
    return (
        f"<figure><img src='{C.PHOTOS}{name}.jpg'><figcaption><span class='caption'>A hen.</span> "
        f"<span class='attribution'><span class='source'>Jo</span>, {licence_html}</span></figcaption></figure>"
    )


def cc(code):
    return f"<a class='license' href='http://creativecommons.org/licenses/{code}/4.0/'>CC</a>"


def test_keeps_only_freely_licensed_photos():
    html = "".join([
        figure(cc("by"), "by"), figure(cc("by-sa"), "sa"), figure(cc("by-nc"), "nc"), figure(cc("by-nd"), "nd"),
        figure(cc("by-nc-sa"), "ncsa"), figure("Getty Images", "getty"), figure("Public domain, via Commons", "pd"),
    ])
    kept = {p["url"].removeprefix(C.PHOTOS): p["license_note"] for p in C.free_photos(html)}
    assert kept == {"by.jpg": "CC BY 4.0", "sa.jpg": "CC BY-SA 4.0", "pd.jpg": "Public domain"}
    assert C.free_photos(figure(cc("by")))[0] | {"url": ""} == {"url": "", "caption": "A hen.", "credit": "Jo", "license_note": "CC BY 4.0"}


def test_an_image_from_another_host_is_not_taken():
    assert C.free_photos(figure(cc("by")).replace(C.PHOTOS, "https://example.com/")) == []
