import type { Article } from "../api/types";

export function makeArticle(over: Partial<Article> = {}): Article {
  return {
    id: 1,
    source: "wikinews",
    url: "https://en.wikinews.org/wiki/Example",
    title: "Bees return to the city",
    author: "A. Writer",
    publishedAt: "2009-03-04T00:00:00Z",
    categories: ["Environment"],
    bodyHtml: "<p>Bees were seen on the roof.</p>",
    wordCount: 120,
    license: "CC BY 2.5",
    repostNote: null,
    images: [],
    rail: { nearby: [] },
    ...over,
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
