import { afterEach, describe, expect, it } from "vitest";
import { startAnalytics, track } from "./analytics";

const scripts = () => [...document.head.querySelectorAll("script")].map((s) => s.src);

afterEach(() => {
  delete window._paq;
  document.head.querySelectorAll("script").forEach((s) => s.remove());
});

describe("analytics", () => {
  it("counts nothing away from the live site", () => {
    startAnalytics("localhost");
    track("Comment", "Sent");
    expect(window._paq).toBeUndefined();
    expect(scripts()).toEqual([]);
  });

  it("turns cookies off before counting the visit", () => {
    startAnalytics("thereply.news");
    const commands = window._paq!.map((c) => c[0]);
    expect(commands.indexOf("disableCookies")).toBeLessThan(commands.indexOf("trackPageView"));
    expect(scripts()).toEqual(["https://firat.baselakasha.com/tjzqckc.php"]);
    track("Comment", "Sent");
    expect(window._paq!.at(-1)).toEqual(["trackEvent", "Comment", "Sent"]);
  });
});
