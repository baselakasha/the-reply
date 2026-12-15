import type { ReactNode } from "react";
import styles from "./NewspaperPage.module.css";

interface Props {
  masthead: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}

export function NewspaperPage({ masthead, children, footer }: Props) {
  return (
    <div className={styles.page}>
      {masthead}
      <main className={styles.main}>{children}</main>
      {footer && <footer className={styles.footer}>{footer}</footer>}
    </div>
  );
}
