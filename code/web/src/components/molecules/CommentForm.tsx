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
          placeholder="Write a comment…"
          autoComplete="off"
        />
      </div>
      <div className={styles.row}>
        <Button type="submit" disabled={!value.trim()}>Send</Button>
        <span className={styles.hint}>Never posted or saved. It only finds your story.</span>
      </div>
      <div className={styles.chips}>
        {EXAMPLES.map((e) => <Chip key={e} onClick={() => onChange(e)}>{e}</Chip>)}
      </div>
    </form>
  );
}
