import { describe, expect, it } from "vitest";
import { prepareBody } from "./body";

describe("prepareBody", () => {
  it("removes inline photos, because photos are shown from the image list", () => {
    const { html } = prepareBody('<p>Text</p><figure><img src="https://e.com/a.jpg"><figcaption>cap</figcaption></figure><img src="https://e.com/b.jpg">');
    expect(html).toBe('<p data-lead="">Text</p>');
  });

  it("removes paragraphs left empty by that, but keeps one that holds a link", () => {
    const { html } = prepareBody('<p>  </p><p><img src="https://e.com/a.jpg"></p><p><a href="https://e.com">link</a></p><p>Kept</p>');
    expect(html).toBe('<p data-lead=""><a href="https://e.com">link</a></p><p>Kept</p>');
  });

  it("gives each heading an id and lists them in order", () => {
    const { html, headings } = prepareBody("<h2>One</h2><p>a</p><h3>Two</h3><p>b</p><h4> Three </h4>");
    expect(headings).toEqual([
      { id: "s1", text: "One" },
      { id: "s2", text: "Two" },
      { id: "s3", text: "Three" },
    ]);
    expect(html).toContain('<h2 id="s1">One</h2>');
    expect(html).toContain('<h3 id="s2">Two</h3>');
  });

  it("skips blank headings but still numbers the ones after them by position", () => {
    const { headings } = prepareBody("<h2></h2><h2>Real</h2>");
    expect(headings).toEqual([{ id: "s2", text: "Real" }]);
  });

  it("leaves a heading-free story alone", () => {
    const { html, headings } = prepareBody("<p>One</p><p>Two <b>bold</b></p>");
    expect(headings).toEqual([]);
    expect(html).toBe('<p data-lead="">One</p><p>Two <b>bold</b></p>');
  });

  it("puts the drop cap on the first real paragraph, after a bold standfirst", () => {
    const { html } = prepareBody("<p><b>A standfirst.</b></p><p>Story starts.</p><p>More.</p>");
    expect(html).toBe('<p><b>A standfirst.</b></p><p data-lead="">Story starts.</p><p>More.</p>');
  });

  it("gives no drop cap when the story opens with a heading, a list or a number", () => {
    expect(prepareBody("<h2>Title</h2><p>Text</p>").html).not.toContain("data-lead");
    expect(prepareBody("<ul><li>x</li></ul><p>Text</p>").html).not.toContain("data-lead");
    expect(prepareBody("<p>1,200 people came.</p>").html).not.toContain("data-lead");
  });

  it("keeps a drop cap when the opening is a quotation mark followed by a letter", () => {
    expect(prepareBody("<p>“We did it,” she said.</p>").html).toContain("data-lead");
  });

  it("handles an empty body", () => {
    expect(prepareBody("")).toEqual({ html: "", headings: [] });
  });

  it("does not run scripts in the text it is given", () => {
    // The text is already cleaned on the server; this only checks that parsing it here has no side effect.
    (globalThis as { pwned?: boolean }).pwned = false;
    prepareBody('<p>Hi</p><img src="x" onerror="globalThis.pwned = true">');
    expect((globalThis as { pwned?: boolean }).pwned).toBe(false);
  });
});

describe("prepareBody related links", () => {
  it("drops a 'Related:' link line but keeps a normal paragraph that mentions the word", () => {
    const { html } = prepareBody('<p>Story.</p><p>Related: <a href="https://e.com/x">Another story</a></p><p>Related reading is good.</p>');
    expect(html).toBe('<p data-lead="">Story.</p><p>Related reading is good.</p>');
  });
});

describe("a 1x1 page view counter", () => {
  it("stays in the text while other images go", () => {
    const counter = '<img src="https://counter.theconversation.com/content/1/count.gif" width="1" height="1">';
    const { html } = prepareBody(`<p>Words.</p><p>${counter}</p><img src="https://example.com/photo.jpg">`);
    expect(html).toContain("counter.theconversation.com");
    expect(html).not.toContain("photo.jpg");
  });
});

describe("empty lists", () => {
  it("drops bullets with nothing in them, and the heading left with no list", () => {
    const { html, headings } = prepareBody('<p>Words.</p><h2>References</h2><ul><li> </li><li><a href="https://e.com"></a></li></ul><ul><li>Kept</li></ul>');
    expect(html).not.toContain("References");
    expect(html).toContain("Kept");
    expect(headings).toEqual([]);
  });
});
