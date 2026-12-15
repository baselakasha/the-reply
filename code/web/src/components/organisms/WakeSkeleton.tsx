import type { skeletonBars } from "../../lib/skeleton";
import { HandNote } from "../atoms/HandNote";
import { SkeletonSlot } from "../molecules/SkeletonSlot";
import styles from "./WakeSkeleton.module.css";

/** The empty front page. Its lines wake up (darken) as the reader types. */
export function WakeSkeleton({ bars, loading }: { bars: ReturnType<typeof skeletonBars>; loading: boolean }) {
  return (
    <div className={styles.skeleton} aria-busy="true">
      <h1 className="sr-only">Write a comment to load a story</h1>
      <div className={styles.hand}>
        <HandNote>{loading ? "Setting the type…" : "Empty on purpose. Write below."}</HandNote>
      </div>
      <SkeletonSlot tag="Headline" bars={bars.headLines} tall />
      <SkeletonSlot tag="Story" bars={bars.col1} bars2={bars.col2} />
    </div>
  );
}
