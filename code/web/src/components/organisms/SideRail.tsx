import type { Article } from "../../api/types";
import { archiveAge } from "../../lib/format";
import type { skeletonBars } from "../../lib/skeleton";
import { ArchiveStamp } from "../atoms/ArchiveStamp";
import { RailLink } from "../molecules/RailLink";
import { SkeletonSlot } from "../molecules/SkeletonSlot";
import styles from "./SideRail.module.css";

interface Props {
  article: Article | null;
  bars: ReturnType<typeof skeletonBars>;
  onOpen: (id: number) => void;
}

/** The date stamp, then "You might also wonder": the stories nearest in meaning to this one. */
export function SideRail({ article, bars, onOpen }: Props) {
  const age = archiveAge(article?.publishedAt ?? null);
  return (
    <aside className={styles.rail} aria-label="More stories">
      {article ? (
        <div className={`${styles.stack} rise`}>
          {article.publishedAt && age && (
            <div className={styles.stamp}>
              <ArchiveStamp iso={article.publishedAt} tier={age.tier} years={age.years} />
            </div>
          )}
          {article.rail.nearby.length > 0 && (
            <RailLink label="You might also wonder" items={article.rail.nearby} onOpen={onOpen} />
          )}
        </div>
      ) : (
        <div className={styles.stack}>
          <SkeletonSlot tag="You might also wonder" bars={bars.railB} />
        </div>
      )}
    </aside>
  );
}
