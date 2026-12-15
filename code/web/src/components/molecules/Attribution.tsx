import { SOURCE_NAMES } from "../../config";
import type { Article } from "../../api/types";
import { Slug } from "../atoms/Slug";
import styles from "./Attribution.module.css";

type Props = Pick<Article, "source" | "url" | "license" | "repostNote">;

export function Attribution({ source, url, license, repostNote }: Props) {
  const name = SOURCE_NAMES[source] ?? source;
  return (
    <aside className={styles.box} aria-label="Source and licence">
      <Slug>{name} · {license}</Slug>
      <p>
        From <strong>{name}</strong>, licensed {license}.{" "}
        <a href={url} target="_blank" rel="noreferrer noopener">Read the original</a>.
      </p>
      {repostNote && <p className={styles.note}>{repostNote}</p>}
    </aside>
  );
}
