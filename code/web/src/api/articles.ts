import { withUsablePhotos } from "../lib/photos";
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

async function get(path: string, signal?: AbortSignal, init?: RequestInit): Promise<Article> {
  const res = await fetch(path, { signal, ...init });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: string } | null;
    throw new ApiError(`The newsroom is closed (HTTP ${res.status}).`, res.status, body?.error ?? null);
  }
  return withUsablePhotos((await res.json()) as Article);
}

/**
 * The article that best fits the reader's comment. The comment goes in the request body (never the URL)
 * and is only embedded on the server, then dropped: it is not logged or stored.
 */
export const fetchMatch = (comment: string, seen: number[], signal?: AbortSignal) =>
  get("/api/match", signal, {
    method: "POST",
    headers: { "content-type": "application/json" },
    // `seen` lets the server skip stories this reader has already been shown (ids only, from their own browser).
    body: JSON.stringify({ comment, seen }),
  });

export const fetchRandom = (gentle: boolean, signal?: AbortSignal) =>
  get(`/api/articles/random?gentle=${gentle}`, signal);

export const fetchWellKnown = (gentle: boolean, signal?: AbortSignal) =>
  get(`/api/articles/well-known?gentle=${gentle}`, signal);

export const fetchById = (id: number, gentle: boolean, signal?: AbortSignal) =>
  get(`/api/articles/${id}?gentle=${gentle}`, signal);
