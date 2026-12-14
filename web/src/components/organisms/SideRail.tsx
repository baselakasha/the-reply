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

/** "The other side" and "You might also wonder". Both are random picks until search exists. */
export function SideRail({ article, bars, onOpen }: Props) {
  return (
    <aside className={styles.rail} aria-label="More stories">
      {article ? (
        <div className={`${styles.stack} rise`}>
          {article.rail.otherSide && <RailLink label="The other side" item={article.rail.otherSide} onOpen={onOpen} />}
          {article.rail.mightWonder && <RailLink label="You might also wonder" item={article.rail.mightWonder} onOpen={onOpen} />}
        </div>
      ) : (
        <div className={styles.stack}>
          <SkeletonSlot tag="The other side" bars={bars.railA} />
          <SkeletonSlot tag="You might also wonder" bars={bars.railB} />
        </div>
      )}
    </aside>
  );
}
