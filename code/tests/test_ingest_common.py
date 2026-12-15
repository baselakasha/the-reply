"""Shared ingest helpers: HTML cleaning, text extraction, env loading and the article upsert."""
import os

from ingest import common


def test_clean_html_keeps_allowed_markup():
    html = '<p>Hi <b>there</b> <a href="https://example.com/x">link</a></p><figure><img src="https://e.com/a.jpg" alt="a"></figure>'
    assert common.clean_html(html) == (
        '<p>Hi <b>there</b> <a href="https://example.com/x" rel="noopener noreferrer">link</a></p>'
        '<figure><img src="https://e.com/a.jpg" alt="a"></figure>'
    )


def test_clean_html_removes_scripts_handlers_and_unsafe_links():
    dirty = ('<p onclick="x()">a</p><script>alert(1)</script><iframe src="https://e.com"></iframe>'
             '<a href="javascript:alert(1)">bad</a><img src="data:image/png;base64,AAAA" alt="x">')
    out = common.clean_html(dirty)
    assert "script" not in out and "alert" not in out
    assert "onclick" not in out and "iframe" not in out
    assert "javascript:" not in out and "data:" not in out


def test_clean_html_drops_attributes_that_are_not_allowed():
    out = common.clean_html('<p style="color:red" class="x" id="y">a</p><img src="https://e.com/a.jpg" width="9" alt="z">')
    assert out == '<p>a</p><img src="https://e.com/a.jpg" alt="z">'


def test_html_to_text_puts_blocks_on_separate_lines_and_drops_figures():
    html = "<p>First&nbsp;one</p><p>Second</p><figure><img src='x'><figcaption>A caption</figcaption></figure><p>Third</p>"
    assert common.html_to_text(html) == "First one\nSecond\nThird"


def test_html_to_text_can_keep_figures():
    assert "A caption" in common.html_to_text("<figure><figcaption>A caption</figcaption></figure>", drop_figures=False)


def test_html_to_text_of_nothing_is_empty():
    assert common.html_to_text("") == ""


def test_load_env_reads_values_but_never_overrides(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text('# a comment\nNEW_ONE="quoted value"\nSINGLE=\'single\'\nEXISTING=from-file\n\nnot a pair\n')
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setenv("EXISTING", "from-shell")
    monkeypatch.delenv("NEW_ONE", raising=False)
    monkeypatch.delenv("SINGLE", raising=False)
    common.load_env()
    assert os.environ["NEW_ONE"] == "quoted value"
    assert os.environ["SINGLE"] == "single"
    assert os.environ["EXISTING"] == "from-shell"
    monkeypatch.delenv("NEW_ONE")
    monkeypatch.delenv("SINGLE")


def test_load_env_without_a_file_is_a_no_op(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    common.load_env()


class FakeCursor:
    def __init__(self, new_id=7):
        self.calls = []
        self.new_id = new_id

    def execute(self, sql, params=None):
        self.calls.append((" ".join(sql.split()), params))

    def fetchone(self):
        return (self.new_id,)


def test_save_article_upserts_then_replaces_the_images():
    cur = FakeCursor(new_id=42)
    article = {"source": "wikinews", "source_id": "1", "title": "T"}
    images = [
        {"url": "https://e.com/a.jpg", "caption": "cap", "credit": "me", "license_note": "CC0"},
        {"url": "https://e.com/b.jpg"},
    ]
    assert common.save_article(cur, article, images) == 42
    kinds = [c[0].split()[0] for c in cur.calls]
    assert kinds == ["INSERT", "DELETE", "INSERT", "INSERT"]
    assert cur.calls[0][1] is article
    assert cur.calls[1][1] == (42,)
    assert cur.calls[2][1] == (42, 0, "https://e.com/a.jpg", "cap", "me", "CC0")
    assert cur.calls[3][1] == (42, 1, "https://e.com/b.jpg", None, None, None)  # optional fields default to None


def test_save_article_with_no_images_still_clears_old_ones():
    cur = FakeCursor()
    common.save_article(cur, {}, [])
    assert [c[0].split()[0] for c in cur.calls] == ["INSERT", "DELETE"]


def test_the_upsert_is_keyed_on_source_and_source_id():
    assert "ON CONFLICT (source, source_id) DO UPDATE" in " ".join(common.UPSERT.split())
