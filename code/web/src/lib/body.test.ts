import { describe, expect, it } from "vitest";
import { prepareBody } from "./body";

describe("prepareBody", () => {
  it("removes inline photos, because photos are shown from the image list", () => {
    const { html } = prepareBody('<p>Text</p><figure><img src="https://e.com/a.jpg"><figcaption>cap</figcaption></figure><img src="https://e.com/b.jpg">');
    expect(html).toBe("<p>Text</p>");
  });

  it("removes paragraphs left empty by that, but keeps one that holds a link", () => {
    const { html } = prepareBody('<p>  </p><p><img src="https://e.com/a.jpg"></p><p><a href="https://e.com">link</a></p><p>Kept</p>');
    expect(html).toBe('<p><a href="https://e.com">link</a></p><p>Kept</p>');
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
    expect(html).toBe("<p>One</p><p>Two <b>bold</b></p>");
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
