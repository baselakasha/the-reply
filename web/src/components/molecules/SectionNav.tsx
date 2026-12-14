import styles from "./SectionNav.module.css";

export function SectionNav({ headings }: { headings: { id: string; text: string }[] }) {
  return (
    <nav aria-label="In this story" className={styles.nav}>
      {headings.map((h) => <a key={h.id} href={`#${h.id}`}>{h.text}</a>)}
    </nav>
  );
}
