export interface PreparedBody {
  html: string;
  headings: { id: string; text: string }[];
}

/**
 * The ingest keeps photos inline as <figure> blocks. Photos are shown from `images` (with credit and
 * licence), so they are removed from the text here to avoid showing each one twice. Headings get ids
 * so a section nav can link to them. Input is already sanitised by nh3 at ingest.
 */
/** A paragraph that is one bold run, as a standfirst is. */
function isStandfirst(p: Element): boolean {
  const bold = p.querySelector(":scope > b, :scope > strong");
  return !!bold && bold.textContent?.trim() === p.textContent?.trim();
}

export function prepareBody(html: string): PreparedBody {
  const doc = new DOMParser().parseFromString(html, "text/html");
  // The Conversation's republishing rules require its 1x1 page view counter to stay in the text.
  doc.querySelectorAll('figure, img:not([src^="https://counter.theconversation.com/"])').forEach((el) => el.remove());
  // "Related: <link to another story>" lines are navigation on the original site, not part of the story.
  doc.querySelectorAll("p").forEach((p) => {
    if (/^related:?\s/i.test(p.textContent?.trim() ?? "") && p.querySelector("a")) p.remove();
  });
  doc.querySelectorAll("p").forEach((p) => {
    if (!p.textContent?.trim() && !p.querySelector("a, img")) p.remove();
  });
  // The drop cap belongs on the first real paragraph of the story: not on a bold standfirst, and not on a
  // paragraph that comes after a heading, list or quotation.
  let first = doc.body.firstElementChild;
  while (first && first.tagName === "P" && isStandfirst(first)) first = first.nextElementSibling;
  if (first?.tagName === "P" && /^["'“‘(]?\p{L}/u.test(first.textContent?.trim() ?? "")) first.setAttribute("data-lead", "");
  const headings: PreparedBody["headings"] = [];
  doc.querySelectorAll("h2, h3, h4").forEach((h, i) => {
    const text = h.textContent?.trim();
    if (!text) return;
    h.id = `s${i + 1}`;
    headings.push({ id: h.id, text });
  });
  return { html: doc.body.innerHTML, headings };
}
