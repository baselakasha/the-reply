import type { PreparedBody } from "../../lib/body";
import styles from "./ArticleBody.module.css";

interface Props {
  body: PreparedBody;
  /** Two justified columns for short stories; one reading column for long ones. */
  columns?: boolean;
}

/** The only place article HTML is injected. It was sanitised with nh3 at ingest. */
export function ArticleBody({ body, columns = false }: Props) {
  return (
    <div
      className={`${styles.body} ${columns ? styles.columns : ""}`}
      dangerouslySetInnerHTML={{ __html: body.html }}
    />
  );
}
