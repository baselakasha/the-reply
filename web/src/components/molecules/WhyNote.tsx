import { HandNote } from "../atoms/HandNote";
import { Slug } from "../atoms/Slug";
import styles from "./WhyNote.module.css";

/** The red-pencil note on a story. It is labelled as ours: the story itself is never written by AI. */
export function WhyNote({ label = "Why you got this", children }: { label?: string; children: string }) {
  return (
    <div className={styles.note}>
      <Slug>{label}</Slug>
      <HandNote>{children}</HandNote>
    </div>
  );
}
