import type { Bar } from "../../lib/skeleton";
import { Slug } from "../atoms/Slug";
import { SkeletonBar } from "../atoms/SkeletonBar";
import styles from "./SkeletonSlot.module.css";

interface Props {
  tag: string;
  bars: Bar[];
  /** Second column of lines (the two-column story slot). */
  bars2?: Bar[];
  tall?: boolean;
}

/** A dashed placeholder box with a floating tag, like an empty slot on a page layout. */
export function SkeletonSlot({ tag, bars, bars2, tall }: Props) {
  return (
    <div className={styles.slot} aria-hidden="true">
      <span className={styles.tag}><Slug>{tag}</Slug></span>
      <div className={`${styles.cols} ${bars2 ? styles.two : ""}`}>
        <div className={styles.col}>
          {bars.map((b, i) => <SkeletonBar key={i} width={b.width} on={b.on} tall={tall} />)}
        </div>
        {bars2 && (
          <div className={`${styles.col} ${styles.second}`}>
            {bars2.map((b, i) => <SkeletonBar key={i} width={b.width} on={b.on} />)}
          </div>
        )}
      </div>
    </div>
  );
}
