import { Button } from "../atoms/Button";
import { Heading } from "../atoms/Heading";
import styles from "./ErrorPanel.module.css";

export function ErrorPanel({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className={styles.panel} role="alert">
      <Heading level={2} size="title">Stop the presses.</Heading>
      <p className={styles.text}>{message}</p>
      <div><Button onClick={onRetry}>Back to your comment</Button></div>
    </div>
  );
}
