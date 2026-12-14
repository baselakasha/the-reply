import type { FormEvent } from "react";
import { Button } from "../atoms/Button";
import { Chip } from "../atoms/Chip";
import { TextInput } from "../atoms/TextInput";
import styles from "./CommentForm.module.css";

const EXAMPLES = ["I'm so tired of Mondays", "I want to feel hopeful", "Tell me something weird"];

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
      <label htmlFor="note" className="sr-only">Your comment</label>
      <div className={styles.box}>
        <TextInput
          id="note"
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
