import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, makeArticle } from "../test/fixtures";
import { DOC } from "../lib/doc";
import { HomePage } from "./HomePage";

const fetchMock = vi.fn();

/** A fake server: GENTLE_ONLY setting, and what /api/match answers with. */
function serve({ gentleOnly = true, match = () => jsonResponse(makeArticle()) }: { gentleOnly?: boolean; match?: () => Response } = {}) {
  fetchMock.mockImplementation((url: string) => {
    if (url === "/api/config") return Promise.resolve(jsonResponse({ gentleOnly }));
    if (url === "/api/match") return Promise.resolve(match());
    if (url.startsWith("/api/articles/well-known")) return Promise.resolve(jsonResponse(makeArticle({ id: 99, title: "A famous story" })));
    return Promise.resolve(jsonResponse({ error: "not_found" }, 404));
  });
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  // Photos never load in a test browser; the story has none anyway.
  vi.stubGlobal("Image", class {});
});
afterEach(() => vi.useRealTimers());

async function writeAndSend(text: string) {
  await userEvent.type(screen.getByLabelText("Your comment"), text);
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
}

describe("HomePage", () => {
  it("opens on the comment box, with nothing sent yet", async () => {
    serve();
    render(<HomePage />);
    expect(screen.getByLabelText("Your comment")).toBeTruthy();
    expect(screen.getByText("Page 1 · reserved for you")).toBeTruthy();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/config"));
    expect(fetchMock.mock.calls.every(([url]) => url === "/api/config")).toBe(true);
  });

  it("goes from a comment to the matching story", async () => {
    serve({ match: () => jsonResponse(makeArticle({ title: "Bees return to the city", bodyHtml: "<p>Bees were seen on the roof.</p>" })) });
    render(<HomePage />);
    await writeAndSend("I love bees");
    expect(screen.getByText("Choosing a story…")).toBeTruthy();
    expect(await screen.findByRole("heading", { name: "Bees return to the city" }, { timeout: 3000 })).toBeTruthy();
    expect(screen.getByText("Bees were seen on the roof.")).toBeTruthy();
    expect(document.title).toBe("Bees return to the city · The Reply");
    // The reader's own comment is shown back to them, and they can write another.
    expect(screen.getByText(/I love bees/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Write another comment" })).toBeTruthy();
  });

  it("sends the comment only in the request body", async () => {
    serve();
    render(<HomePage />);
    await writeAndSend("secret opinion");
    await screen.findByRole("heading", { name: "Bees return to the city" }, { timeout: 3000 });
    const calls = fetchMock.mock.calls;
    expect(calls.some(([url]) => String(url).includes("secret"))).toBe(false);
    const match = calls.find(([url]) => url === "/api/match")!;
    expect(JSON.parse(match[1].body).comment).toBe("secret opinion");
  });

  it("shows the nothing-matched page with a well-known story", async () => {
    serve({ match: () => jsonResponse({ error: "no_match" }, 404) });
    render(<HomePage />);
    await writeAndSend("zzzz");
    expect(await screen.findByText(/Nothing matched/, {}, { timeout: 3000 })).toBeTruthy();
    expect(screen.getByRole("button", { name: "A famous story" })).toBeTruthy();
  });

  it("shows the error panel, and the reader can go back and try again", async () => {
    serve({ match: () => jsonResponse({ error: "server_error" }, 503) });
    render(<HomePage />);
    await writeAndSend("hello");
    expect((await screen.findByRole("alert", {}, { timeout: 3000 })).textContent).toContain("HTTP 503");
    await userEvent.click(screen.getByRole("button", { name: "Back to your comment" }));
    expect((screen.getByLabelText("Your comment") as HTMLInputElement).value).toBe("");
  });

  it("writes another comment from a story", async () => {
    serve();
    render(<HomePage />);
    await writeAndSend("bees");
    await userEvent.click(await screen.findByRole("button", { name: "Write another comment" }, { timeout: 3000 }));
    expect((screen.getByLabelText("Your comment") as HTMLInputElement).value).toBe("");
  });

  it("shows a long story in the long-form layout", async () => {
    serve({ match: () => jsonResponse(makeArticle({ wordCount: 1500, title: "A long read" })) });
    render(<HomePage />);
    await writeAndSend("bees");
    expect(await screen.findByRole("heading", { name: "A long read" }, { timeout: 3000 })).toBeTruthy();
  });

  describe("the Gentle edition switch", () => {
    it("is hidden when the server only serves gentle stories", async () => {
      serve({ gentleOnly: true });
      render(<HomePage />);
      await waitFor(() => expect(fetchMock).toHaveBeenCalled());
      await act(async () => {});
      expect(screen.queryByRole("switch")).toBeNull();
    });

    it("appears when the server allows a choice, and is remembered", async () => {
      serve({ gentleOnly: false });
      render(<HomePage />);
      const sw = await screen.findByRole("switch");
      expect(sw.getAttribute("aria-checked")).toBe("false");
      await userEvent.click(sw);
      expect(screen.getByRole("switch").getAttribute("aria-checked")).toBe("true");
      expect(localStorage.getItem("reply.gentle")).toBe("1");
    });

    it("asks for gentle stories when switched on", async () => {
      localStorage.setItem("reply.gentle", "1");
      serve({ gentleOnly: false, match: () => jsonResponse({ error: "no_match" }, 404) });
      render(<HomePage />);
      await screen.findByRole("switch");
      await writeAndSend("zzzz");
      await screen.findByText(/Nothing matched/, {}, { timeout: 3000 });
      expect(fetchMock.mock.calls.some(([url]) => url === "/api/articles/well-known?gentle=true")).toBe(true);
    });
  });

  it("opens the documentation from the peeking tab and closes it again", async () => {
    serve();
    const user = userEvent.setup();
    render(<HomePage />);
    expect(screen.queryByRole("dialog")).toBeNull();
    await user.click(screen.getByRole("button", { name: DOC.title }));
    expect(await screen.findByRole("dialog", { name: DOC.title })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("opens the documentation straight from a ?about link, and tidies the address on closing", async () => {
    serve();
    window.history.replaceState(null, "", "/?about");
    render(<HomePage />);
    expect(await screen.findByRole("dialog", { name: DOC.title })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(window.location.search).toBe("");
  });

  it("shows the About note at first and closes it for good; the footer opens the documentation", async () => {
    serve();
    const { unmount } = render(<HomePage />);
    expect(screen.getByRole("complementary", { name: "About this newspaper" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("complementary", { name: "About this newspaper" })).toBeNull();
    expect(localStorage.getItem("reply.about")).toBe("closed");

    unmount(); // a new visit: it stays closed
    render(<HomePage />);
    expect(screen.queryByRole("complementary", { name: "About this newspaper" })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "About this paper" }));
    expect(await screen.findByRole("dialog", { name: DOC.title })).toBeTruthy();
    expect(localStorage.getItem("reply.about")).toBe("closed");
  });
});
