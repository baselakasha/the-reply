import type { ArticleImage } from "../api/types";
import { useImageSize } from "./useImageSize";

export type PhotoKind = "pending" | "none" | "wide" | "tall" | "small" | "several";

/** Picks the photo treatment from the design: none, wide, tall, old-and-small, or several. */
export function usePhotoKind(images: ArticleImage[]): PhotoKind {
  const size = useImageSize(images[0]?.url);
  if (images.length === 0) return "none";
  if (size === null) return "pending";
  if (size === "error") return images.length > 1 ? "several" : "none";
  if (images.length >= 2) return "several";
  if (size.h / size.w >= 1.15) return "tall";
  if (Math.max(size.w, size.h) < 520) return "small";
  return "wide";
}
