import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, fetchById, fetchMatch, fetchWellKnown } from "../api/articles";
import type { Article } from "../api/types";
import { track } from "../lib/analytics";
import { getSeen, markSeen } from "../lib/seen";

export type Phase =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "loaded"; article: Article }
  | { kind: "nomatch"; fallback: Article | null }
  | { kind: "error"; message: string };

// Real picks take milliseconds; keep a short pause so the "choosing a story" moment is felt.
const MIN_PAUSE_MS = 1200;

/**
 * The reader's edition: write a comment, send it, get the article that fits it. The comment is sent once,
 * only to be embedded on the server; it is not stored or logged.
 */
export function useEdition(gentle: boolean) {
  const [comment, setComment] = useState("");
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const runId = useRef(0);
  const controller = useRef<AbortController | null>(null);

  // Browser history: each step is its own entry, so Back returns to the form and Forward reopens the article.
  // An entry holds only an article id, never the comment, so the comment still never leaves the page.
  const start = useCallback(
    async (loader: (signal: AbortSignal) => Promise<Article>, push = true) => {
      if (push) window.history.pushState({ view: "busy" }, "");
      const id = ++runId.current;
      controller.current?.abort();
      const ctl = new AbortController();
      controller.current = ctl;
      setPhase({ kind: "loading" });
      const pause = new Promise((resolve) => setTimeout(resolve, MIN_PAUSE_MS));
      try {
        const [article] = await Promise.all([loader(ctl.signal), pause]);
        if (id === runId.current) {
          markSeen(article.id);
          window.history.replaceState({ article: article.id }, "");
          setPhase({ kind: "loaded", article });
        }
      } catch (err) {
        if (id !== runId.current || ctl.signal.aborted) return;
        if (err instanceof ApiError && err.code === "no_match") {
          const fallback = await fetchWellKnown(gentle, ctl.signal).catch(() => null);
          if (id === runId.current) {
            window.history.replaceState({ view: "nomatch" }, "");
            setPhase({ kind: "nomatch", fallback });
          }
          return;
        }
        setPhase({ kind: "error", message: err instanceof Error ? err.message : "Something went wrong." });
      }
    },
    [gentle],
  );

  const send = useCallback(() => {
    if (!comment.trim()) return;
    track("Comment", "Sent"); // that one was sent, never its words
    void start((signal) => fetchMatch(comment.trim(), getSeen(), signal));
  }, [comment, start]);

  const openArticle = useCallback(
    (articleId: number) => void start((signal) => fetchById(articleId, gentle, signal)),
    [gentle, start],
  );

  const again = useCallback(() => {
    runId.current++;
    controller.current?.abort();
    setComment("");
    setPhase({ kind: "idle" });
    // From an article, keep it one step back; from an error or "nothing matched" page, just replace it.
    if (window.history.state?.article !== undefined) window.history.pushState({ view: "idle" }, "");
    else window.history.replaceState({ view: "idle" }, "");
  }, []);

  useEffect(() => {
    window.history.replaceState({ view: "idle" }, "");
    const onPop = (e: PopStateEvent) => {
      const articleId = e.state?.article;
      if (typeof articleId === "number") {
        void start((signal) => fetchById(articleId, gentle, signal), false);
        return;
      }
      runId.current++;
      controller.current?.abort();
      setPhase({ kind: "idle" });
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [start, gentle]);

  /** Dev preview of the "nothing matched" page: open the app with ?preview=nomatch. */
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("preview") !== "nomatch") return;
    setComment("flamingos");
    void start(() => Promise.reject(new ApiError("preview", 404, "no_match")));
  }, [start]);

  return { comment, setComment, phase, send, openArticle, again };
}
