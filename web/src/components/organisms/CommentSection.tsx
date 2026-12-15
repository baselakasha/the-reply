import type { Phase } from "../../hooks/useEdition";
import { Button } from "../atoms/Button";
import { Slug } from "../atoms/Slug";
import { CommentEcho } from "../molecules/CommentEcho";
import { CommentForm } from "../molecules/CommentForm";
import styles from "./CommentSection.module.css";

interface Props {
  phase: Phase;
  comment: string;
  onComment: (value: string) => void;
  onSend: () => void;
  onAgain: () => void;
}

/** Where the reader writes. The comment is shown back to them; when sent, it is only embedded to pick a story and is never stored. */
export function CommentSection({ phase, comment, onComment, onSend, onAgain }: Props) {
  return (
    <section className={styles.section} aria-label="Comments">
      <Slug>Comments</Slug>
      {phase.kind === "idle" && <CommentForm value={comment} onChange={onComment} onSubmit={onSend} />}
      {phase.kind === "loading" && <CommentEcho comment={comment} showOwner={false} />}
      {phase.kind === "loaded" && (
        <div className={`${styles.after} rise`}>
          <CommentEcho comment={comment} />
          <div><Button onClick={onAgain}>Write another comment</Button></div>
        </div>
      )}
    </section>
  );
}
