// Visit counting with Matomo, on the author's own server, without cookies. See docs/analytics.md.
// Never pass anything a reader wrote to these functions.

const SERVER = "https://firat.baselakasha.com";
const SITE_ID = "5";
const HOST = "thereply.news"; // local development and tests are not counted

declare global {
  interface Window { _paq?: unknown[][] }
}

/** Loads Matomo and counts this visit. Clicks on links to other sites (GitHub, sources) are counted by Matomo itself. */
export function startAnalytics(hostname = window.location.hostname) {
  if (hostname !== HOST) return;
  window._paq = window._paq ?? [];
  window._paq.push(
    ["disableCookies"], // must come before the first page view
    ["setTrackerUrl", `${SERVER}/bgofhzy.php`],
    ["setSiteId", SITE_ID],
    ["trackPageView"],
    ["enableLinkTracking"],
  );
  const script = document.createElement("script");
  script.async = true;
  script.src = `${SERVER}/tjzqckc.php`;
  document.head.appendChild(script);
}

/** Counts that something happened. Does nothing where Matomo is not loaded. */
export function track(category: string, action: string) {
  window._paq?.push(["trackEvent", category, action]);
}
