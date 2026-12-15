import type { RailItem } from "../../api/types";
import { yearOf } from "../../lib/format";
import { Slug } from "../atoms/Slug";
import styles from "./RailLink.module.css";

interface Props {
  label: string;
  items: RailItem[];
  onOpen: (id: number) => void;
}

/** A labelled list of story links, each with its year. */
export function RailLink({ label, items, onOpen }: Props) {
  return (
    <section className={styles.rail}>
      <Slug tone="accent">{label}</Slug>
      <ul className={styles.list}>
        {items.map((item) => {
          const year = yearOf(item.publishedAt);
          return (
            <li key={item.id}>
              <button type="button" className={styles.link} onClick={() => onOpen(item.id)}>
                {item.title}
              </button>
              {year && <span className={styles.year}>{year}</span>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
