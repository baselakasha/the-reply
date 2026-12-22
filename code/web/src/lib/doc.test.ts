import { describe, expect, it } from "vitest";
import { DOC, parseDoc } from "./doc";

describe("parseDoc", () => {
  it("turns headings into sections and keeps their blocks in order", () => {
    const { title, sections } = parseDoc(`<!-- # not this -->
# The page

## First one
[diagram]
### Small
Two lines
of one paragraph.

- a
- b
## Second`);
    expect(title).toBe("The page");
    expect(sections.map((s) => [s.id, s.title])).toEqual([["1-first-one", "First one"], ["2-second", "Second"]]);
    expect(sections[0].blocks).toEqual([
      { kind: "diagram" },
      { kind: "heading", text: "Small" },
      { kind: "paragraph", text: "Two lines of one paragraph." },
      { kind: "list", items: ["a", "b"] },
    ]);
  });

  it("finds a title, sections and the diagram in the real page", () => {
    expect(DOC.title).not.toBe("");
    expect(DOC.sections.length).toBeGreaterThan(0);
    expect(DOC.sections.flatMap((s) => s.blocks)).toContainEqual({ kind: "diagram" });
  });
});
