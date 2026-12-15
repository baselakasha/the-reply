import type { ReactNode } from "react";
import styles from "./Slug.module.css";

/** Small mono uppercase label (slugs, datelines, tags). */
export function Slug({ tone = "muted", children }: { tone?: "muted" | "accent" | "ink"; children: ReactNode }) {
  return <span className={`${styles.slug} ${styles[tone]}`}>{children}</span>;
}
