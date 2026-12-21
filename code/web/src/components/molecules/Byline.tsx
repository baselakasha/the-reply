import { bylineText, creditList } from "../../lib/format";
import styles from "./Byline.module.css";

/** The full credit, one line per author. */
export function Byline({ author }: { author: string | null }) {
  const [first, ...others] = creditList(author);
  return (
    <div className={styles.byline}>
      <div>{bylineText(first ?? null)}</div>
      {others.map((credit) => <div key={credit}>{credit}</div>)}
    </div>
  );
}
