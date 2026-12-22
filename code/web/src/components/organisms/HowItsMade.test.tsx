import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MAP_TEXT, PARTS } from "../../content/howIMadeThisPaper";
import { DOC } from "../../lib/doc";
import { LINKS, TALL, WIDE } from "../../lib/systemMap";
import HowItsMade from "./HowItsMade";

describe(DOC.title, () => {
  it("has a section for every entry in the contents", () => {
    render(<HowItsMade onClose={() => {}} />);
    for (const link of screen.getByRole("navigation", { name: "Contents" }).querySelectorAll("a")) {
      expect(document.querySelector(link.getAttribute("href")!)).not.toBeNull();
    }
    expect(document.querySelectorAll("section")).toHaveLength(DOC.sections.length);
  });

  it("explains a part of the diagram when it is clicked", () => {
    render(<HowItsMade onClose={() => {}} />);
    expect(screen.queryByText(MAP_TEXT.why)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: (name) => name.startsWith(PARTS.judge.name), pressed: false }));
    expect(screen.getByText(MAP_TEXT.why)).toBeTruthy();
    expect(screen.getByRole("heading", { name: PARTS.judge.name })).toBeTruthy();
  });

  it("joins every part to another, and places it on both maps", () => {
    const parts = Object.keys(PARTS).sort();
    expect([...new Set(LINKS.flat())].sort()).toEqual(parts);
    expect(Object.keys(WIDE.at).sort()).toEqual(parts);
    expect(Object.keys(TALL.at).sort()).toEqual(parts);
  });

  it("closes from the button, the Esc key and a click outside", () => {
    const onClose = vi.fn();
    render(<HowItsMade onClose={onClose} />);
    const sheet = screen.getByRole("dialog");
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    fireEvent(sheet, new Event("cancel", { cancelable: true }));
    fireEvent.click(sheet);
    expect(onClose).toHaveBeenCalledTimes(3);
  });
});
