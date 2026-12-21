import { describe, expect, it } from "vitest";
import { archiveAge, bylineText, creditList, shortAuthor, formatDate, readMinutes, stampDate, todayLine, yearOf } from "./format";

describe("formatDate", () => {
  it("writes the date in full, in UTC", () => {
    expect(formatDate("2009-03-04T00:00:00Z")).toBe("4 March 2009");
    expect(formatDate("2009-12-31T23:59:59Z")).toBe("31 December 2009"); // not pushed into the next day by the local zone
  });
  it("gives null when there is no date", () => {
    expect(formatDate(null)).toBeNull();
    expect(formatDate("")).toBeNull();
  });
});

describe("stampDate", () => {
  it("is the big date on the rubber stamp", () => {
    expect(stampDate("2009-03-04T00:00:00Z")).toBe("4 MAR 2009");
    expect(stampDate("2024-12-31T23:00:00Z")).toBe("31 DEC 2024");
  });
});

describe("todayLine", () => {
  it("names the weekday and the full date", () => {
    expect(todayLine(new Date(2026, 11, 15))).toMatch(/^Tuesday,? 15 December 2026$/); // ICU versions differ on the comma
  });
});

describe("archiveAge", () => {
  const now = new Date("2026-06-01T00:00:00Z");
  it.each([
    ["2026-01-01T00:00:00Z", 0, "Fresh", 0],
    ["2025-06-01T00:00:00Z", 1, "A few years ago", 1],
    ["2022-01-01T00:00:00Z", 1, "A few years ago", 4],
    ["2021-01-01T00:00:00Z", 2, "From the archive", 5],
    ["2015-01-01T00:00:00Z", 2, "From the archive", 11],
    ["2014-01-01T00:00:00Z", 3, "From the deep archive", 12],
    ["2004-01-01T00:00:00Z", 3, "From the deep archive", 22],
  ])("%s is tier %i (%s, %i years)", (iso, tier, label, years) => {
    expect(archiveAge(iso, now)).toEqual({ tier, label, years });
  });
  it("never reports a negative age for a date in the future", () => {
    expect(archiveAge("2030-01-01T00:00:00Z", now)?.years).toBe(0);
  });
  it("is null with no date", () => {
    expect(archiveAge(null, now)).toBeNull();
  });
});

describe("readMinutes", () => {
  it("rounds at about 230 words a minute, never below one", () => {
    expect(readMinutes(0)).toBe(1);
    expect(readMinutes(100)).toBe(1);
    expect(readMinutes(345)).toBe(2);
    expect(readMinutes(2300)).toBe(10);
  });
});

describe("yearOf", () => {
  it("gives the UTC year as text", () => {
    expect(yearOf("2009-03-04T00:00:00Z")).toBe("2009");
    expect(yearOf("2009-12-31T23:59:59Z")).toBe("2009");
    expect(yearOf(null)).toBeNull();
  });
});

describe("bylineText", () => {
  it("adds 'Words by' to a plain name, and leaves a ready-made credit alone", () => {
    expect(bylineText("Ann Lee")).toBe("Words by Ann Lee");
    expect(bylineText("Interviews by Georgina Lawton")).toBe("Interviews by Georgina Lawton");
    expect(bylineText(null)).toBe("Unsigned");
  });
});

describe("long credits", () => {
  const two = "Ann Lee, Lecturer, A University; Bo Chan, Professor of Entomology, B University";
  it("keeps short ones as they are and reduces long ones to names", () => {
    expect(shortAuthor("Ann Lee")).toBe("Ann Lee");
    expect(shortAuthor(two)).toBe("Ann Lee and Bo Chan");
    expect(shortAuthor(`${two}; Cy Ode, Fellow, C University`)).toBe("Ann Lee and 2 others");
    expect(shortAuthor(null)).toBe("Unsigned");
  });
  it("lists one entry per author", () => {
    expect(creditList(two)).toHaveLength(2);
    expect(creditList(null)).toEqual([]);
  });
});
