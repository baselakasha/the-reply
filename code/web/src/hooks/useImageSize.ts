import { useEffect, useState } from "react";

export type ImageSize = { w: number; h: number } | "error" | null;

/** Natural size of a photo (null while loading, "error" if it cannot be loaded). Sizes are not stored in the database. */
export function useImageSize(url: string | undefined): ImageSize {
  const [size, setSize] = useState<ImageSize>(null);
  useEffect(() => {
    setSize(null);
    if (!url) return;
    const img = new Image();
    img.referrerPolicy = "no-referrer";
    img.onload = () => setSize({ w: img.naturalWidth, h: img.naturalHeight });
    img.onerror = () => setSize("error");
    img.src = url;
    return () => {
      img.onload = null;
      img.onerror = null;
    };
  }, [url]);
  return size;
}
