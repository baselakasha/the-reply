import { Slug } from "../atoms/Slug";
import styles from "./CommentEcho.module.css";

export function CommentEcho({ note, showOwner = true }: { note: string; showOwner?: boolean }) {
  return (
    <div className={styles.echo}>
      <div className={styles.text}>{note}</div>
      {showOwner && <Slug>You · only you can see this</Slug>}
    </div>
  );
}
