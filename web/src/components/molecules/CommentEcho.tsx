import { Slug } from "../atoms/Slug";
import styles from "./CommentEcho.module.css";

export function CommentEcho({ comment, showOwner = true }: { comment: string; showOwner?: boolean }) {
  return (
    <div className={styles.echo}>
      <div className={styles.text}>{comment}</div>
      {showOwner && <Slug>You · only you can see this</Slug>}
    </div>
  );
}
