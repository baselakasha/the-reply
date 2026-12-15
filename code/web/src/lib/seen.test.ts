import { describe, expect, it, vi } from "vitest";
import { getSeen, markSeen } from "./seen";

describe("seen stories", () => {
  it("starts empty", () => {
    expect(getSeen()).toEqual([]);
  });

  it("remembers ids oldest first", () => {
    markSeen(5);
    markSeen(9);
    expect(getSeen()).toEqual([5, 9]);
  });

  it("moves a story seen again to the end, without duplicating it", () => {
    markSeen(1);
    markSeen(2);
    markSeen(1);
    expect(getSeen()).toEqual([2, 1]);
  });

  it("keeps only the latest 100", () => {
    for (let i = 1; i <= 120; i++) markSeen(i);
    const seen = getSeen();
    expect(seen).toHaveLength(100);
    expect(seen[0]).toBe(21);
    expect(seen[99]).toBe(120);
  });

  it("is kept under one key in this browser only", () => {
    markSeen(3);
    expect(JSON.parse(localStorage.getItem("reply.seen")!)).toEqual([3]);
  });

  it("ignores stored junk instead of crashing", () => {
    localStorage.setItem("reply.seen", "{not json");
    expect(getSeen()).toEqual([]);
    localStorage.setItem("reply.seen", '{"a":1}');
    expect(getSeen()).toEqual([]);
    localStorage.setItem("reply.seen", '[1, "two", 3.5, null, 4]');
    expect(getSeen()).toEqual([1, 4]); // only whole numbers
  });

  it("does not crash when storage is blocked (private mode)", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(getSeen()).toEqual([]);
    expect(() => markSeen(1)).not.toThrow();
  });
});
