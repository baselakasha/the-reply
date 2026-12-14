export interface PreparedBody {
  html: string;
  headings: { id: string; text: string }[];
}

/**
 * The ingest keeps photos inline as <figure> blocks. Photos are shown from `images` (with credit and
 * licence), so they are removed from the text here to avoid showing each one twice. Headings get ids
 * so a section nav can link to them. Input is already sanitised by nh3 at ingest.
 */
export function prepareBody(html: string): PreparedBody {
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("figure, img").forEach((el) => el.remove());
  doc.querySelectorAll("p").forEach((p) => {
    if (!p.textContent?.trim() && !p.querySelector("a")) p.remove();
  });
  const headings: PreparedBody["headings"] = [];
  doc.querySelectorAll("h2, h3, h4").forEach((h, i) => {
    const text = h.textContent?.trim();
    if (!text) return;
    h.id = `s${i + 1}`;
    headings.push({ id: h.id, text });
  });
  return { html: doc.body.innerHTML, headings };
}
