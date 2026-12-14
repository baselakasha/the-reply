import { useState } from "react";
import type { ArticleImage } from "../../api/types";
import { photoCredit } from "./PhotoFigure";
import { PhotoFigure } from "./PhotoFigure";
import styles from "./PhotoMosaic.module.css";

/** Several photos: one big, one small, and a "+N" tile that opens the rest. Credits stay listed below. */
export function PhotoMosaic({ images }: { images: ArticleImage[] }) {
  const [open, setOpen] = useState(false);
  const [first, second, ...more] = images;
  return (
    <section className={styles.wrap} aria-label="Photos">
      {open ? (
        <div className={styles.all}>
          {images.map((img) => <PhotoFigure key={img.url} image={img} />)}
        </div>
      ) : (
        <div className={styles.grid}>
          <div className={styles.big}><img src={first.url} alt={first.caption ?? ""} referrerPolicy="no-referrer" /></div>
          <div className={`${styles.small} ${more.length === 0 ? styles.fill : ""}`}>
            <img src={second.url} alt={second.caption ?? ""} referrerPolicy="no-referrer" />
          </div>
          {more.length > 0 && (
            <button type="button" className={styles.more} onClick={() => setOpen(true)} aria-label={`Show ${more.length} more photos`}>
              +{more.length}
            </button>
          )}
        </div>
      )}
      {!open && (
        <ol className={styles.credits}>
          {images.slice(0, 2).map((img, i) => (
            <li key={img.url}>
              {img.caption ?? `Photo ${i + 1}`}
              {photoCredit(img) && <span> Photo: {photoCredit(img)}</span>}
            </li>
          ))}
          {more.length > 0 && <li>Credits for the other {more.length} appear when you open them.</li>}
        </ol>
      )}
    </section>
  );
}
