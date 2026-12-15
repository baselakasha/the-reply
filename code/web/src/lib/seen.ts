const KEY = "reply.seen";
const MAX = 100;

/** Ids of the articles this reader has already been shown, oldest first. Kept in this browser only. */
export function getSeen(): number[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((n): n is number => Number.isInteger(n)).slice(-MAX) : [];
  } catch {
    return [];
  }
}

export function markSeen(id: number): void {
  try {
    const next = [...getSeen().filter((n) => n !== id), id].slice(-MAX);
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // Storage blocked (private mode): variety just resets on reload.
  }
}
