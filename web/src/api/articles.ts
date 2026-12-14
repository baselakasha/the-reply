import type { Article } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string | null,
  ) {
    super(message);
  }
}

async function get(path: string, signal?: AbortSignal): Promise<Article> {
  const res = await fetch(path, { signal });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: string } | null;
    throw new ApiError(`The newsroom is closed (HTTP ${res.status}).`, res.status, body?.error ?? null);
  }
  return (await res.json()) as Article;
}

// The reader's comment is deliberately never sent: until search exists the pick is random.
export const fetchRandom = (gentle: boolean, signal?: AbortSignal) =>
  get(`/api/articles/random?gentle=${gentle}`, signal);

export const fetchWellKnown = (gentle: boolean, signal?: AbortSignal) =>
  get(`/api/articles/well-known?gentle=${gentle}`, signal);

export const fetchById = (id: number, gentle: boolean, signal?: AbortSignal) =>
  get(`/api/articles/${id}?gentle=${gentle}`, signal);
