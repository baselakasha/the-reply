import { describe, expect, it } from "vitest";
import type { Article } from "../api/types";
import { isPhotoUrl, withUsablePhotos } from "./photos";

describe("isPhotoUrl", () => {
  it("accepts ordinary photos, with or without an extension", () => {
    expect(isPhotoUrl("https://globalvoices.org/wp-content/uploads/2016/02/savingbees_ensia.jpg")).toBe(true);
    expect(isPhotoUrl("https://upload.wikimedia.org/wikipedia/commons/thumb/a/a6/Photo.jpg/300px-Photo.jpg")).toBe(true);
    expect(isPhotoUrl("https://media.guim.co.uk/abc/0_0_2060_1648/master/2060.jpg?width=620")).toBe(true);
    expect(isPhotoUrl("https://example.com/image/12345")).toBe(true);
  });

  it("rejects tracking pixels, HEIC photos and audio or video files", () => {
    expect(isPhotoUrl("http://ensia.com/republished.php?title=The%20newest%20strategy")).toBe(false);
    expect(isPhotoUrl("https://globalvoices.org/wp-content/uploads/2025/04/IMG_1273.heic")).toBe(false);
    expect(isPhotoUrl("https://upload.wikimedia.org/wikipedia/commons/8/89/Traralgon_song.ogg")).toBe(false);
    expect(isPhotoUrl("not a url")).toBe(false);
  });
});

describe("withUsablePhotos", () => {
  it("drops the unusable photos and keeps the rest in order", () => {
    const article = { images: [{ url: "https://a.test/one.jpg" }, { url: "http://ensia.com/republished.php?x=1" }] } as Article;
    expect(withUsablePhotos(article).images.map((i) => i.url)).toEqual(["https://a.test/one.jpg"]);
  });
});
