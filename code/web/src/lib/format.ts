const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

export function formatDate(iso: string | null): string | null {
  if (!iso) return null;
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** "12 MAR 2009", the big date on the rubber stamp. */
export function stampDate(iso: string): string {
  const d = new Date(iso);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

export function todayLine(now = new Date()): string {
  return now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

export type ArchiveTier = 0 | 1 | 2 | 3;
export const TIER_LABELS = ["Fresh", "A few years ago", "From the archive", "From the deep archive"] as const;

/** The age ladder from the design: fresh, a few years ago, from the archive, from the deep archive. */
export function archiveAge(iso: string | null, now = new Date()): { tier: ArchiveTier; label: string; years: number } | null {
  if (!iso) return null;
  const years = Math.max(0, now.getUTCFullYear() - new Date(iso).getUTCFullYear());
  const tier: ArchiveTier = years < 1 ? 0 : years < 5 ? 1 : years < 12 ? 2 : 3;
  return { tier, label: TIER_LABELS[tier], years };
}

/** "Words by Ann Lee", unless the source already wrote it as a credit ("Interviews by Ann Lee", "Ann Lee in Paris"). */
export function bylineText(author: string | null): string {
  if (!author) return "Unsigned";
  return /\bby\b/i.test(author) ? author : `Words by ${author}`;
}

export function readMinutes(wordCount: number): number {
  return Math.max(1, Math.round(wordCount / 230));
}

export function yearOf(iso: string | null): string | null {
  return iso ? String(new Date(iso).getUTCFullYear()) : null;
}
