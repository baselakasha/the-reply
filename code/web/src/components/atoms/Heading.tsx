import type { ReactNode } from "react";
import styles from "./Heading.module.css";

interface Props {
  level?: 1 | 2 | 3;
  size?: "headline" | "title" | "rail";
  children: ReactNode;
}

export function Heading({ level = 2, size = "title", children }: Props) {
  const Tag = `h${level}` as const;
  return <Tag className={`${styles.heading} ${styles[size]}`}>{children}</Tag>;
}
