import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, makeArticle } from "../test/fixtures";
import { useConfig } from "./useConfig";
import { useEdition } from "./useEdition";
import { useGentle } from "./useGentle";
import { usePhotoKind } from "./usePhotoKind";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

describe("useConfig", () => {
  it("is null until the server answers, then holds its settings", async () => {
    fetchMock.mockResolvedValue(jsonResponse({ gentleOnly: false }));
    const { result } = renderHook(() => useConfig());
    expect(result.current).toBeNull();
    await waitFor(() => expect(result.current).toEqual({ gentleOnly: false }));
    expect(fetchMock).toHaveBeenCalledWith("/api/config");
  });

  it.each([
    ["the server errors", () => fetchMock.mockResolvedValue(new Response("", { status: 500 }))],
    ["the network fails", () => fetchMock.mockRejectedValue(new TypeError("offline"))],
  ])("stays on the safe side (gentle only) when %s", async (_why, arrange) => {
    arrange();
    const { result } = renderHook(() => useConfig());
    await waitFor(() => expect(result.current).toEqual({ gentleOnly: true }));
  });
});

describe("useGentle", () => {
  it("starts off, and remembers the choice in this browser", () => {
    const { result } = renderHook(() => useGentle());
    expect(result.current.gentle).toBe(false);
    act(() => result.current.toggle());
    expect(result.current.gentle).toBe(true);
    expect(localStorage.getItem("reply.gentle")).toBe("1");
    act(() => result.current.toggle());
    expect(result.current.gentle).toBe(false);
    expect(localStorage.getItem("reply.gentle")).toBe("0");
  });

  it("starts on when it was left on last time", () => {
    localStorage.setItem("reply.gentle", "1");
    expect(renderHook(() => useGentle()).result.current.gentle).toBe(true);
  });
});

describe("usePhotoKind", () => {
  // The natural size of a photo is only known once the browser has loaded it, so the picture is faked.
  class FakeImage {
    static last: FakeImage;
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    naturalWidth = 0;
    naturalHeight = 0;
    referrerPolicy = "";
    src = "";
    constructor() {
      FakeImage.last = this;
    }
    load(w: number, h: number) {
      this.naturalWidth = w;
      this.naturalHeight = h;
      this.onload?.();
    }
  }
  beforeEach(() => vi.stubGlobal("Image", FakeImage));
  const photo = (url = "https://e.com/a.jpg") => ({ url, caption: null, credit: null, licenseNote: null });

  it("is 'none' without photos", () => {
    expect(renderHook(() => usePhotoKind([])).result.current).toBe("none");
  });

  it("is 'pending' until the first photo has loaded", () => {
    const { result } = renderHook(() => usePhotoKind([photo()]));
    expect(result.current).toBe("pending");
  });

  it("loads photos without sending a referrer", () => {
    renderHook(() => usePhotoKind([photo("https://e.com/x.jpg")]));
    expect(FakeImage.last.referrerPolicy).toBe("no-referrer");
    expect(FakeImage.last.src).toBe("https://e.com/x.jpg");
  });

  it.each([
    ["wide", 1200, 800],
    ["tall", 600, 900],
    ["small", 300, 250],
  ])("is '%s' for a single %ix%i photo", (kind, w, h) => {
    const { result } = renderHook(() => usePhotoKind([photo()]));
    act(() => FakeImage.last.load(w, h));
    expect(result.current).toBe(kind);
  });

  it("is 'several' for two or more photos, whatever the size", () => {
    const { result } = renderHook(() => usePhotoKind([photo(), photo("https://e.com/b.jpg")]));
    act(() => FakeImage.last.load(600, 900));
    expect(result.current).toBe("several");
  });

  it("drops a single photo that cannot load, but keeps a set that has another", () => {
    const one = renderHook(() => usePhotoKind([photo()]));
    act(() => FakeImage.last.onerror?.());
    expect(one.result.current).toBe("none");
    const two = renderHook(() => usePhotoKind([photo(), photo("https://e.com/b.jpg")]));
    act(() => FakeImage.last.onerror?.());
    expect(two.result.current).toBe("several");
  });
});

describe("useEdition", () => {
  const PAUSE = 1200;

  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  /** Route the fake server: /api/match answers with `match`, everything else by path. */
  function serve(routes: Record<string, () => Response | Promise<Response>>) {
    fetchMock.mockImplementation((url: string) => {
      const handler = routes[url.split("?")[0]];
      return handler ? handler() : Promise.resolve(jsonResponse({ error: "not_found" }, 404));
    });
  }

  async function sendComment(result: { current: ReturnType<typeof useEdition> }, text = "bees are great") {
    act(() => result.current.setComment(text));
    act(() => result.current.send());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PAUSE);
    });
  }

  it("starts idle with an empty comment", () => {
    const { result } = renderHook(() => useEdition(false));
    expect(result.current.phase).toEqual({ kind: "idle" });
    expect(result.current.comment).toBe("");
  });

  it("does nothing when the comment is blank", () => {
    const { result } = renderHook(() => useEdition(false));
    act(() => result.current.setComment("   "));
    act(() => result.current.send());
    expect(fetchMock).not.toHaveBeenCalled();
    expect(result.current.phase.kind).toBe("idle");
  });

  it("loads, waits out the short pause, then shows the article", async () => {
    serve({ "/api/match": () => jsonResponse(makeArticle({ id: 7 })) });
    const { result } = renderHook(() => useEdition(false));
    act(() => result.current.setComment("  bees  "));
    act(() => result.current.send());
    expect(result.current.phase.kind).toBe("loading");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PAUSE - 100);
    });
    expect(result.current.phase.kind).toBe("loading"); // the answer is in, but the "choosing a story" moment is kept
    await act(async () => {
      await vi.advanceTimersByTimeAsync(200);
    });
    expect(result.current.phase).toMatchObject({ kind: "loaded", article: { id: 7 } });
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).comment).toBe("bees"); // trimmed
  });

  it("remembers the article as seen and sends the seen ids next time", async () => {
    serve({ "/api/match": () => jsonResponse(makeArticle({ id: 7 })) });
    const { result } = renderHook(() => useEdition(false));
    await sendComment(result);
    expect(JSON.parse(localStorage.getItem("reply.seen")!)).toEqual([7]);
    act(() => result.current.again());
    await sendComment(result, "more bees");
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).seen).toEqual([7]);
  });

  it("puts only an article id in the browser history, never the comment", async () => {
    serve({ "/api/match": () => jsonResponse(makeArticle({ id: 7 })) });
    const { result } = renderHook(() => useEdition(false));
    await sendComment(result, "a very private thought");
    expect(window.history.state).toEqual({ article: 7 });
    expect(JSON.stringify(window.history.state)).not.toContain("private");
    expect(window.location.href).not.toContain("private");
  });

  it("shows a well-known story when nothing matched", async () => {
    serve({
      "/api/match": () => jsonResponse({ error: "no_match" }, 404),
      "/api/articles/well-known": () => jsonResponse(makeArticle({ id: 99 })),
    });
    const { result } = renderHook(() => useEdition(true));
    await sendComment(result);
    expect(result.current.phase).toMatchObject({ kind: "nomatch", fallback: { id: 99 } });
    expect(fetchMock.mock.calls[1][0]).toBe("/api/articles/well-known?gentle=true");
  });

  it("still says nothing matched when the fallback story cannot be fetched either", async () => {
    serve({
      "/api/match": () => jsonResponse({ error: "no_match" }, 404),
      "/api/articles/well-known": () => jsonResponse({ error: "server_error" }, 503),
    });
    const { result } = renderHook(() => useEdition(false));
    await sendComment(result);
    expect(result.current.phase).toEqual({ kind: "nomatch", fallback: null });
  });

  it("shows an error for any other failure, and Write again returns to the form with an empty comment", async () => {
    serve({ "/api/match": () => jsonResponse({ error: "server_error" }, 503) });
    const { result } = renderHook(() => useEdition(false));
    await sendComment(result);
    expect(result.current.phase).toEqual({ kind: "error", message: "The newsroom is closed (HTTP 503)." });
    act(() => result.current.again());
    expect(result.current.phase).toEqual({ kind: "idle" });
    expect(result.current.comment).toBe("");
  });

  it("shows an error when the network is down", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    const { result } = renderHook(() => useEdition(false));
    await sendComment(result);
    expect(result.current.phase).toEqual({ kind: "error", message: "Failed to fetch" });
  });

  it("opens a story from the side rail by id, using the gentle setting", async () => {
    serve({ "/api/articles/12": () => jsonResponse(makeArticle({ id: 12 })) });
    const { result } = renderHook(() => useEdition(true));
    act(() => result.current.openArticle(12));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PAUSE);
    });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/articles/12?gentle=true");
    expect(result.current.phase).toMatchObject({ kind: "loaded", article: { id: 12 } });
  });

  it("ignores a slow answer that arrives after the reader started over", async () => {
    let release!: (r: Response) => void;
    serve({ "/api/match": () => new Promise<Response>((resolve) => (release = resolve)) });
    const { result } = renderHook(() => useEdition(false));
    act(() => result.current.setComment("bees"));
    act(() => result.current.send());
    act(() => result.current.again());
    await act(async () => {
      release(jsonResponse(makeArticle({ id: 5 })));
      await vi.advanceTimersByTimeAsync(PAUSE);
    });
    expect(result.current.phase).toEqual({ kind: "idle" });
    expect(localStorage.getItem("reply.seen")).toBeNull(); // not marked as seen either
  });

  it("only keeps the answer to the latest request", async () => {
    const answers = [makeArticle({ id: 1 }), makeArticle({ id: 2 })];
    serve({ "/api/match": () => jsonResponse(answers.shift()) });
    const { result } = renderHook(() => useEdition(false));
    act(() => result.current.setComment("one"));
    act(() => result.current.send());
    act(() => result.current.send());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PAUSE);
    });
    expect(result.current.phase).toMatchObject({ kind: "loaded", article: { id: 2 } });
  });

  it("goes back to the form when the reader presses Back to the start", async () => {
    serve({ "/api/match": () => jsonResponse(makeArticle({ id: 7 })) });
    const { result } = renderHook(() => useEdition(false));
    await sendComment(result);
    expect(result.current.phase.kind).toBe("loaded");
    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate", { state: { view: "idle" } }));
    });
    expect(result.current.phase).toEqual({ kind: "idle" });
  });

  it("reopens the article when the reader goes Forward again", async () => {
    serve({ "/api/articles/7": () => jsonResponse(makeArticle({ id: 7 })) });
    const { result } = renderHook(() => useEdition(false));
    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate", { state: { article: 7 } }));
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PAUSE);
    });
    expect(result.current.phase).toMatchObject({ kind: "loaded", article: { id: 7 } });
  });

  it("shows the nothing-matched page for ?preview=nomatch", async () => {
    window.history.replaceState(null, "", "/?preview=nomatch");
    serve({ "/api/articles/well-known": () => jsonResponse(makeArticle({ id: 3 })) });
    const { result } = renderHook(() => useEdition(false));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(PAUSE);
    });
    expect(result.current.phase).toMatchObject({ kind: "nomatch" });
  });
});
