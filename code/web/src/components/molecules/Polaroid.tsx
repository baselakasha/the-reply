import type { ArticleImage } from "../../api/types";
import { photoCredit } from "./PhotoFigure";
import styles from "./Polaroid.module.css";

/** Old and small photos: a taped print on a paper mat, so a small image never gets stretched. */
export function Polaroid({ image }: { image: ArticleImage }) {
  const credit = photoCredit(image);
  return (
    <figure className={styles.mat}>
      <div className={styles.print}>
        <span className={styles.tape} />
        <img src={image.url} alt={image.caption ?? ""} referrerPolicy="no-referrer" />
      </div>
      {(image.caption || credit) && (
        <figcaption>{image.caption}{credit && <span> Photo: {credit}</span>}</figcaption>
      )}
    </figure>
  );
}
