import type { Article } from "../../api/types";
import type { skeletonBars } from "../../lib/skeleton";
import { RailLink } from "../molecules/RailLink";
import { SkeletonSlot } from "../molecules/SkeletonSlot";
import styles from "./SideRail.module.css";

interface Props {
  article: Article | null;
  bars: ReturnType<typeof skeletonBars>;
  onOpen: (id: number) => void;
}

/** "You might also wonder": the stories nearest in meaning to this one. */
export function SideRail({ article, bars, onOpen }: Props) {
  return (
    <aside className={styles.rail} aria-label="More stories">
      {article ? (
        <div className={`${styles.stack} rise`}>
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
