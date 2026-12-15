import { describe, expect, it } from "vitest";
import { skeletonBars } from "./skeleton";

const all = (s: ReturnType<typeof skeletonBars>) => [...s.headLines, ...s.col1, ...s.col2, ...s.railB];
const awake = (s: ReturnType<typeof skeletonBars>) => all(s).filter((b) => b.on).length;

describe("skeletonBars", () => {
  it("has 17 bars, all asleep before anything is typed", () => {
    const s = skeletonBars(0);
    expect(all(s)).toHaveLength(17);
    expect(awake(s)).toBe(0);
    expect(s.progress).toBe(0);
  });

  it("wakes bars as the comment grows", () => {
    expect(awake(skeletonBars(6))).toBe(5); // a quarter of the 20-step scale
    expect(awake(skeletonBars(12))).toBe(10);
  });

  it("wakes every bar at 24 characters and stays there", () => {
    expect(awake(skeletonBars(24))).toBe(17);
    expect(awake(skeletonBars(500))).toBe(17);
    expect(skeletonBars(500).progress).toBe(1);
  });

  it("wakes the bars in reading order: headline first, then columns, then the rail", () => {
    const s = skeletonBars(2); // 2 of 24 characters, about 2 bars
    expect(s.headLines.map((b) => b.on)).toEqual([true, true]);
    expect(s.col1.every((b) => !b.on)).toBe(true);
  });

  it("wakes everything while loading, whatever was typed", () => {
    expect(awake(skeletonBars(0, true))).toBe(17);
  });

  it("gives widths as percentages", () => {
    for (const bar of all(skeletonBars(0))) expect(bar.width).toMatch(/^\d+%$/);
  });
});
