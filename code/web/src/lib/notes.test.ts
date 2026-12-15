import { describe, expect, it } from "vitest";
import { noMatchNote } from "./notes";

describe("noMatchNote", () => {
  it("is stable for the same seed and cycles through the lines", () => {
    expect(noMatchNote(0)).toBe(noMatchNote(0));
    expect(noMatchNote(3)).toBe(noMatchNote(0));
    expect(new Set([0, 1, 2].map(noMatchNote)).size).toBe(3);
  });
  it("always returns a line, even for odd ids", () => {
    for (const seed of [0, 1, 29999, 123456789]) expect(noMatchNote(seed).length).toBeGreaterThan(0);
  });
});
