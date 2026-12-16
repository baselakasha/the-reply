import styles from "./AboutNote.module.css";

export function AboutNote({ onClose }: { onClose: () => void }) {
  return (
    <aside className={styles.about} aria-label="About this newspaper">
      <div className={styles.top}>
        <span className={styles.lead}>
          In this newspaper, you write the comment, <em>then you see the article.</em>
        </span>
        <button type="button" className={styles.close} onClick={onClose} aria-label="Dismiss">
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M2 2l12 12M14 2L2 14" stroke="currentColor" strokeWidth="2" fill="none" />
          </svg>
        </button>
      </div>
      <p className={styles.small}>
        Write it like a comment under an article, and the real, human-written story that fits it appears. Your comment is never posted or saved.
      </p>
    </aside>
  );
}
