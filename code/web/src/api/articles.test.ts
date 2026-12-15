import { afterEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, makeArticle } from "../test/fixtures";
import { ApiError, fetchById, fetchMatch, fetchRandom, fetchWellKnown } from "./articles";

const fetchMock = vi.fn();

function stubFetch(response: Response | Promise<Response>) {
  fetchMock.mockReset();
  fetchMock.mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);
}

afterEach(() => fetchMock.mockReset());

describe("fetchMatch", () => {
  it("posts the comment in the body, never in the address", async () => {
    stubFetch(jsonResponse(makeArticle()));
    await fetchMatch("I love bees", [4, 5]);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/match");
    expect(url).not.toContain("bees");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "content-type": "application/json" });
    expect(JSON.parse(init.body)).toEqual({ comment: "I love bees", seen: [4, 5] });
  });

  it("returns the article", async () => {
    stubFetch(jsonResponse(makeArticle({ id: 42, title: "Forty-two" })));
    const article = await fetchMatch("x", []);
    expect(article.id).toBe(42);
    expect(article.title).toBe("Forty-two");
  });

  it("passes the abort signal on", async () => {
    stubFetch(jsonResponse(makeArticle()));
    const ctl = new AbortController();
    await fetchMatch("x", [], ctl.signal);
    expect(fetchMock.mock.calls[0][1].signal).toBe(ctl.signal);
  });

  it("raises an ApiError carrying the status and the server's error code", async () => {
    stubFetch(jsonResponse({ error: "no_match" }, 404));
    const err = await fetchMatch("x", []).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(404);
    expect(err.code).toBe("no_match");
    expect(err.message).toBe("The newsroom is closed (HTTP 404).");
  });

  it("copes with an error that is not JSON", async () => {
    stubFetch(new Response("<html>bad gateway</html>", { status: 502 }));
    const err = await fetchMatch("x", []).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(502);
    expect(err.code).toBeNull();
  });

  it("lets a network failure through as it is", async () => {
    fetchMock.mockReset();
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    await expect(fetchMatch("x", [])).rejects.toThrow("Failed to fetch");
  });
});

describe("the other fetches", () => {
  it.each([
    ["fetchRandom", () => fetchRandom(true), "/api/articles/random?gentle=true"],
    ["fetchWellKnown", () => fetchWellKnown(false), "/api/articles/well-known?gentle=false"],
    ["fetchById", () => fetchById(12, true), "/api/articles/12?gentle=true"],
  ])("%s asks for the right address", async (_name, call, url) => {
    stubFetch(jsonResponse(makeArticle()));
    await call();
    expect(fetchMock.mock.calls[0][0]).toBe(url);
    expect(fetchMock.mock.calls[0][1].method).toBeUndefined(); // a plain GET
  });
});
