import type { FormEvent } from "react";
import { Button } from "../atoms/Button";
import { Chip } from "../atoms/Chip";
import { TextInput } from "../atoms/TextInput";
import styles from "./CommentForm.module.css";

// Example comments, written the way a reader would comment under an article. Each was checked against the
// live index and brings up clearly related stories.
const EXAMPLES = [
  "This is why we need to protect the bees. No bees, no food.",
  "Space is the best thing we spend money on. Mind blown again.",
  "Great win, they deserved the championship after such a long season.",
];

interface Props {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
}

export function CommentForm({ value, onChange, onSubmit }: Props) {
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };
  return (
    <form onSubmit={submit} className={styles.form}>
      <label htmlFor="comment" className="sr-only">Your comment</label>
      <div className={styles.box}>
        <TextInput
          id="comment"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Write a comment. Mood, mutter or topic…"
          autoComplete="off"
        />
      </div>
      <div className={styles.row}>
        <Button type="submit" disabled={!value.trim()}>
          <svg width="26" height="26" viewBox="0 0 28 28" aria-hidden="true">
            <rect x="3" y="9" width="22" height="10" rx="5" fill="none" stroke="currentColor" strokeWidth="2" />
            <path d="M10 9v10M18 9v10" stroke="currentColor" strokeWidth="2" />
          </svg>
          Send
        </Button>
        <span className={styles.hint}>Never posted. It only picks your story.</span>
      </div>
      <div className={styles.chips}>
        {EXAMPLES.map((e) => <Chip key={e} onClick={() => onChange(e)}>{e}</Chip>)}
      </div>
    </form>
  );
}
