import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeArticle } from "../test/fixtures";
import { Switch } from "./atoms/Switch";
import { CommentForm } from "./molecules/CommentForm";
import { ErrorPanel } from "./molecules/ErrorPanel";
import { GentleSwitch } from "./molecules/GentleSwitch";
import { Attribution } from "./molecules/Attribution";
import { ArticleMeta } from "./molecules/ArticleMeta";
import { FallbackView } from "./organisms/FallbackView";

describe("CommentForm", () => {
  function setup(value = "") {
    const onChange = vi.fn();
    const onSubmit = vi.fn();
    render(<CommentForm value={value} onChange={onChange} onSubmit={onSubmit} />);
    return { onChange, onSubmit };
  }

  it("reports what is typed", async () => {
    const { onChange } = setup();
    await userEvent.type(screen.getByLabelText("Your comment"), "hi");
    expect(onChange).toHaveBeenLastCalledWith("i"); // controlled: each key reports against the empty value
    expect(onChange).toHaveBeenCalledTimes(2);
  });

  it("will not send a blank comment", async () => {
    const { onSubmit } = setup("   ");
    const send = screen.getByRole("button", { name: "Send" });
    expect((send as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(send);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("sends when the button is pressed, and on Enter", async () => {
    const { onSubmit } = setup("bees");
    expect((screen.getByRole("button", { name: "Send" }) as HTMLButtonElement).disabled).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    await userEvent.type(screen.getByLabelText("Your comment"), "{Enter}");
    expect(onSubmit).toHaveBeenCalledTimes(2);
  });

  it("offers example comments that fill the box", async () => {
    const { onChange } = setup();
    const chips = screen.getAllByRole("button").filter((b) => b.textContent !== "Send");
    expect(chips.length).toBeGreaterThanOrEqual(3);
    await userEvent.click(chips[0]);
    expect(onChange).toHaveBeenCalledWith(chips[0].textContent);
  });

  it("tells the reader the comment is not posted", () => {
    setup();
    expect(screen.getByText(/never posted/i)).toBeTruthy();
  });
});

describe("Switch and GentleSwitch", () => {
  it("is a switch that reports its state to assistive technology", () => {
    render(<Switch label="Gentle edition" checked onChange={() => {}} />);
    const sw = screen.getByRole("switch", { name: /Gentle edition/ });
    expect(sw.getAttribute("aria-checked")).toBe("true");
    expect(sw.textContent).toContain("On");
  });

  it("shows Off when unchecked and calls back when pressed", async () => {
    const onChange = vi.fn();
    render(<GentleSwitch checked={false} onChange={onChange} />);
    const sw = screen.getByRole("switch");
    expect(sw.getAttribute("aria-checked")).toBe("false");
    expect(sw.textContent).toContain("Off");
    await userEvent.click(sw);
    expect(onChange).toHaveBeenCalledTimes(1);
  });
});

describe("ErrorPanel", () => {
  it("announces the message and lets the reader go back", async () => {
    const onRetry = vi.fn();
    render(<ErrorPanel message="The newsroom is closed (HTTP 503)." onRetry={onRetry} />);
    expect(screen.getByRole("alert").textContent).toContain("The newsroom is closed (HTTP 503).");
    await userEvent.click(screen.getByRole("button", { name: "Back to your comment" }));
    expect(onRetry).toHaveBeenCalled();
  });
});

describe("Attribution and ArticleMeta", () => {
  it("credits the source, the licence and links to the original safely", () => {
    render(<Attribution source="globalvoices" url="https://globalvoices.org/x" license="CC BY 3.0" repostNote="Originally on Example." />);
    const link = screen.getByRole("link", { name: "Read the original" });
    expect(link.getAttribute("href")).toBe("https://globalvoices.org/x");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(screen.getByText(/licensed CC BY 3.0/)).toBeTruthy();
    expect(screen.getByText("Originally on Example.")).toBeTruthy();
  });

  it("leaves out the repost note when there is none", () => {
    render(<Attribution source="wikinews" url="https://e.com" license="CC BY 2.5" repostNote={null} />);
    expect(screen.queryByText(/Originally/)).toBeNull();
  });

  it("names the source and shows 'Unsigned' with no author", () => {
    render(<ArticleMeta source="wikinews" author={null} wordCount={460} showReadTime />);
    expect(screen.getByText("Wikinews")).toBeTruthy();
    expect(screen.getByText("Unsigned")).toBeTruthy();
    expect(screen.getByText("2 min")).toBeTruthy();
  });

  it("falls back to the raw source name when it is not known", () => {
    render(<ArticleMeta source="newthing" author="Ann" wordCount={10} />);
    expect(screen.getByText("newthing")).toBeTruthy();
  });
});

describe("FallbackView", () => {
  it("offers the well-known story, which opens by id", async () => {
    const onRead = vi.fn();
    render(<FallbackView fallback={makeArticle({ id: 99, title: "A famous story" })} onRead={onRead} onAgain={() => {}} />);
    expect(screen.getByText(/Nothing matched/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Read it anyway" }));
    expect(onRead).toHaveBeenCalledWith(99);
    await userEvent.click(screen.getByRole("button", { name: "A famous story" }));
    expect(onRead).toHaveBeenCalledTimes(2);
  });

  it("only offers another try when there is no story to suggest", async () => {
    const onAgain = vi.fn();
    render(<FallbackView fallback={null} onRead={() => {}} onAgain={onAgain} />);
    expect(screen.queryByRole("button", { name: "Read it anyway" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Try a different comment" }));
    expect(onAgain).toHaveBeenCalled();
  });
});
