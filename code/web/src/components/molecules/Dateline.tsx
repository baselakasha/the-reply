import { todayLine } from "../../lib/format";
import { Slug } from "../atoms/Slug";
import styles from "./Dateline.module.css";

export function Dateline({ status }: { status: string }) {
  return (
    <div className={styles.line}>
      <Slug>{todayLine()}</Slug>
      <span aria-live="polite" className={styles.live}><Slug>{status}</Slug></span>
      <Slug>Price: one sentence</Slug>
    </div>
  );
}
