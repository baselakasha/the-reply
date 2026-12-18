import { useState } from "react";
import type { ArticleImage } from "../../api/types";
import styles from "./PhotoFigure.module.css";

export function photoCredit(image: ArticleImage): string {
  // Many captions already contain the credit; do not print it twice.
  const credit = image.credit?.replace(/^(photograph|photo|illustration|image)s?:\s*/i, "").trim();  // the page adds "Photo:"
  const creditNotInCaption = credit && !(image.caption ?? "").includes(credit);
  return [creditNotInCaption ? credit : null, image.licenseNote]
    .filter(Boolean)
    .join(" · ");
}

interface Props {
  image: ArticleImage;
  lead?: boolean;
  /** Hide the caption (used where credits are listed separately). */
  bare?: boolean;
}

export function PhotoFigure({ image, lead = false, bare = false }: Props) {
  const [broken, setBroken] = useState(false);
  const credit = photoCredit(image);
  return (
    <figure className={`${styles.figure} ${lead ? styles.lead : ""}`}>
      {broken ? (
        <div className={styles.missing}>Photo unavailable</div>
      ) : (
        <img
          src={image.url}
          alt={image.caption ?? ""}
          loading={lead ? "eager" : "lazy"}
          referrerPolicy="no-referrer"
          onError={() => setBroken(true)}
        />
      )}
      {!bare && (image.caption || credit) && (
        <figcaption>
          {image.caption}
          {credit && <span> Photo: {credit}</span>}
        </figcaption>
      )}
    </figure>
  );
}
