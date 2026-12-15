import { SOURCE_NAMES } from "../../config";
import { readMinutes } from "../../lib/format";
import type { Article } from "../../api/types";
import { Slug } from "../atoms/Slug";
import styles from "./ArticleMeta.module.css";

type Props = Pick<Article, "source" | "author" | "wordCount"> & { showReadTime?: boolean };

export function ArticleMeta({ source, author, wordCount, showReadTime }: Props) {
  return (
    <div className={styles.meta}>
      <Slug tone="accent">{SOURCE_NAMES[source] ?? source}</Slug>
      <Slug>{author ?? "Unsigned"}</Slug>
      {showReadTime && <Slug>{readMinutes(wordCount)} min</Slug>}
    </div>
  );
}
