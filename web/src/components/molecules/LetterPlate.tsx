import styles from "./LetterPlate.module.css";

/** No photo: the first letter and the topic do the picture's job. */
export function LetterPlate({ title, topic }: { title: string; topic: string | null }) {
  const letter = (title.match(/[A-Za-z0-9]/)?.[0] ?? "N").toUpperCase();
  return (
    <div className={styles.plate} aria-hidden="true">
      <span className={styles.letter}>{letter}</span>
      {topic && <span className={styles.topic}>{topic}</span>}
    </div>
  );
}
