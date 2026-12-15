import styles from "./Pigeonholes.module.css";

/** Twelve empty mail slots, one with a question-mark note. The "nothing matched" picture. */
export function Pigeonholes() {
  return (
    <div className={styles.wall} aria-hidden="true">
      {Array.from({ length: 12 }, (_, i) => (
        <div key={i} className={styles.hole}>{i === 6 && <span className={styles.note}>?</span>}</div>
      ))}
    </div>
  );
}
