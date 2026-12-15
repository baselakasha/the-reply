import styles from "./SkeletonBar.module.css";

/** One placeholder line. `on` darkens it (the reader is typing); `height` is 16px for headlines, 7px for text. */
export function SkeletonBar({ width, on, tall = false }: { width: string; on: boolean; tall?: boolean }) {
  return <div className={`${styles.bar} ${on ? styles.on : ""} ${tall ? styles.tall : ""}`} style={{ width }} />;
}
