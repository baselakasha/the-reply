/**
 * Placeholder "Why you got this" lines. There is no matching yet and no LLM at runtime, so these are
 * fixed lines that quote the reader's own words. Replace when matching exists.
 */
function snippet(comment: string): string {
  const t = comment.trim().replace(/\s+/g, " ");
  return t.length > 42 ? `${t.slice(0, 40)}…` : t;
}

const WHY: ((q: string) => string)[] = [
  (q) => `You said “${q}”. The matching desk is out, so this one is a lucky dip.`,
  (q) => `Noted: “${q}”. Our editors are still learning to read. Here is a random story.`,
  (q) => `“${q}.” Fair. We have not built the part that listens, so enjoy a surprise.`,
  (q) => `Received “${q}”. The pigeonholes were drawn at random today.`,
];

export function whyNote(comment: string, articleId: number): string {
  return WHY[articleId % WHY.length](snippet(comment) || "…");
}

const NO_MATCH = [
  "Not even the flamingos. Searched twice.",
  "The archive shrugged. So did the pigeons.",
  "We looked behind the radiator. Nothing.",
];

export function noMatchNote(seed: number): string {
  return NO_MATCH[seed % NO_MATCH.length];
}
