import type { ReactNode } from "react";
import styles from "./HandNote.module.css";

/** The editor's pencil scrawl. Always an "AI note", never news. */
export function HandNote({ children, size = "lg" }: { children: ReactNode; size?: "md" | "lg" }) {
  return <p className={`${styles.hand} ${styles[size]}`}>{children}</p>;
}
