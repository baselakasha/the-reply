import type { Article } from "../api/types";

// Some sources list things that are not pictures a browser can show: republishing tracking pixels
// (ensia.com/republished.php), HEIC photos, and audio or video files. They would show as an empty tile.
const NOT_A_PHOTO = /\.(php|html?|heic|heif|tiff?|pdf|ogv|ogg|oga|webm|mp[34]|mov)$/i;

export function isPhotoUrl(url: string): boolean {
  try {
    return !NOT_A_PHOTO.test(new URL(url).pathname) && !new URL(url).pathname.endsWith("republished.php");
  } catch {
    return false;
  }
}

/** The article with only the photos a browser can show, so the layout is chosen from real photos. */
export function withUsablePhotos(article: Article): Article {
  return { ...article, images: article.images.filter((image) => isPhotoUrl(image.url)) };
}
