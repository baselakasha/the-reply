export interface Bar {
  width: string;
  on: boolean;
}

/** Skeleton lines "wake up" (turn dark) as the reader types; 24 characters wakes everything. */
export function skeletonBars(commentLength: number, awake = false) {
  const p = awake ? 1 : Math.min(1, commentLength / 24);
  let n = Math.round(p * 20);
  const make = (widths: number[]): Bar[] =>
    widths.map((w) => {
      const on = n > 0;
      if (on) n--;
      return { width: `${w}%`, on };
    });
  return {
    progress: p,
    headLines: make([100, 72]),
    col1: make([100, 96, 100, 92, 100, 58]),
    col2: make([100, 94, 100, 98, 86, 40]),
    railA: make([100, 88, 52]),
    railB: make([100, 90, 46]),
  };
}
