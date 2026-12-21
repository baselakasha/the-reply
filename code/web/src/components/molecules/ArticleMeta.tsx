import { SOURCE_NAMES } from "../../config";
import { readMinutes, shortAuthor } from "../../lib/format";
import type { Article } from "../../api/types";
import { Slug } from "../atoms/Slug";
import styles from "./ArticleMeta.module.css";

type Props = Pick<Article, "source" | "author" | "wordCount"> & { showReadTime?: boolean; hideAuthor?: boolean };

export function ArticleMeta({ source, author, wordCount, showReadTime, hideAuthor }: Props) {
  return (
    <div className={styles.meta}>
      <Slug tone="accent">{SOURCE_NAMES[source] ?? source}</Slug>
      {!hideAuthor && <Slug>{shortAuthor(author)}</Slug>}
      {showReadTime && <Slug>{readMinutes(wordCount)} min</Slug>}
    </div>
  );
}
