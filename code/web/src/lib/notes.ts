/** Placeholder lines for the "nothing matched" page. */
const NO_MATCH = [
  "Not even the flamingos. Searched twice.",
  "The archive shrugged. So did the pigeons.",
  "We looked behind the radiator. Nothing.",
];

export function noMatchNote(seed: number): string {
  return NO_MATCH[seed % NO_MATCH.length];
}
