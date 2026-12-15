import type { Article } from "../../api/types";
import { SOURCE_NAMES } from "../../config";
import { archiveAge, yearOf } from "../../lib/format";
import { noMatchNote } from "../../lib/notes";
import { Button } from "../atoms/Button";
import { HandNote } from "../atoms/HandNote";
import { Slug } from "../atoms/Slug";
import { PhotoFigure } from "../molecules/PhotoFigure";
import { Pigeonholes } from "../molecules/Pigeonholes";
import styles from "./FallbackView.module.css";

interface Props {
  fallback: Article | null;
  onRead: (id: number) => void;
  onAgain: () => void;
}

/** "Nothing matched": we say so, then offer a well-known story instead. */
export function FallbackView({ fallback, onRead, onAgain }: Props) {
  const age = fallback ? archiveAge(fallback.publishedAt) : null;
  return (
    <div className={`${styles.wrap} rise`}>
      <div className={styles.top}>
        <div className={styles.left}>
          <h1 className={styles.title}>Searched. <em>Nothing matched.</em></h1>
          <div className={styles.why}>
            <Slug>Why nothing matched</Slug>
            <HandNote>{noMatchNote(fallback?.id ?? 0)}</HandNote>
          </div>
        </div>
        <div className={styles.wall}><Pigeonholes /></div>
      </div>

      <div className={styles.instead}>
        <p className={styles.lead}>So here is something well-known instead.</p>
        {fallback ? (
          <div className={styles.card}>
            <div className={styles.photo}>
              {fallback.images[0] && <PhotoFigure image={fallback.images[0]} />}
            </div>
            <div className={styles.text}>
              <Slug>
                <span className={styles.src}>{SOURCE_NAMES[fallback.source] ?? fallback.source}</span>
                {yearOf(fallback.publishedAt) ? ` · ${yearOf(fallback.publishedAt)}` : ""}
                {age && age.years >= 1 ? ` · ${age.years} years ago` : ""}
              </Slug>
              <button type="button" className={styles.link} onClick={() => onRead(fallback.id)}>{fallback.title}</button>
              <div className={styles.buttons}>
                <Button onClick={() => onRead(fallback.id)}>Read it anyway</Button>
                <Button variant="outline" onClick={onAgain}>Try a different comment</Button>
              </div>
            </div>
          </div>
        ) : (
          <Button variant="outline" onClick={onAgain}>Try a different comment</Button>
        )}
      </div>
    </div>
  );
}
