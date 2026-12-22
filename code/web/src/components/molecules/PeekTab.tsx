import { DOC } from "../../lib/doc";
import styles from "./PeekTab.module.css";

/** The top of a folded paper sticking up from the bottom of the screen. */
export function PeekTab({ onOpen }: { onOpen: () => void }) {
  return (
    <button type="button" className={styles.tab} onClick={onOpen} aria-haspopup="dialog">
      <span>{DOC.title}</span>
      <span aria-hidden="true">↑</span>
    </button>
  );
}
