import { stampDate, TIER_LABELS, type ArchiveTier } from "../../lib/format";
import styles from "./ArchiveStamp.module.css";

interface Props {
  iso: string;
  tier: ArchiveTier;
  years: number;
}

/** Rubber stamp with the story's date. Older stories get a heavier, more tilted stamp. */
export function ArchiveStamp({ iso, tier, years }: Props) {
  return (
    <div className={`${styles.stamp} ${styles[`t${tier}`]}`}>
      <span className={styles.label}>{TIER_LABELS[tier]}</span>
      <span className={styles.date}>{stampDate(iso)}</span>
      {years >= 1 && <span className={styles.label}>{years} {years === 1 ? "year" : "years"} ago</span>}
    </div>
  );
}
