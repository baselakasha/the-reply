import type { RailItem } from "../../api/types";
import { yearOf } from "../../lib/format";
import { Slug } from "../atoms/Slug";
import styles from "./RailLink.module.css";

interface Props {
  label: string;
  item: RailItem;
  onOpen: (id: number) => void;
}

export function RailLink({ label, item, onOpen }: Props) {
  const year = yearOf(item.publishedAt);
  return (
    <section className={styles.rail}>
      <Slug tone="accent">{label}{year ? ` · ${year}` : ""}</Slug>
      <button type="button" className={styles.link} onClick={() => onOpen(item.id)}>
        {item.title}
      </button>
    </section>
  );
}
