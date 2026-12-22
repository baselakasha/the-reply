// Where each part sits on the system map, and which parts are joined by a line.
import type { AREA_NAMES, PartId } from "../content/howIMadeThisPaper";

type Point = [x: number, y: number];
/** An area of the map: everything inside it is run by the same company or lives in the same place. */
export interface Zone { id: keyof typeof AREA_NAMES; x: number; y: number; w: number; h: number }
export interface Layout { width: number; height: number; node: { w: number; h: number }; zones: Zone[]; at: Record<PartId, Point> }

/** For a wide sheet. Units are those of the SVG viewBox; nodes are placed by their centre. */
export const WIDE: Layout = {
  width: 1000,
  height: 640,
  node: { w: 164, h: 58 },
  zones: [
    { id: "browser", x: 10, y: 20, w: 185, h: 140 },
    { id: "cloudflare", x: 10, y: 200, w: 185, h: 140 },
    { id: "publishers", x: 10, y: 500, w: 185, h: 125 },
    { id: "aws", x: 222, y: 10, w: 545, h: 460 },
    { id: "typesafe", x: 795, y: 195, w: 195, h: 275 },
    { id: "github", x: 222, y: 500, w: 545, h: 125 },
  ],
  at: {
    react: [102, 100], cloudflare: [102, 275], sources: [102, 570],
    cloudfront: [320, 275], lambda: [500, 275], s3: [320, 410], search: [500, 95], titan: [676, 175], budget: [676, 72],
    judge: [892, 275], grim: [892, 410], actions: [400, 570], tofu: [655, 570],
  },
};

/** For phones and narrow windows: the same zones, stacked. */
export const TALL: Layout = {
  width: 400,
  height: 1070,
  node: { w: 160, h: 56 },
  zones: [
    { id: "browser", x: 10, y: 10, w: 220, h: 100 },
    { id: "cloudflare", x: 10, y: 130, w: 220, h: 100 },
    { id: "aws", x: 10, y: 250, w: 380, h: 410 },
    { id: "typesafe", x: 10, y: 690, w: 380, h: 100 },
    { id: "github", x: 10, y: 830, w: 380, h: 100 },
    { id: "publishers", x: 10, y: 960, w: 220, h: 100 },
  ],
  at: {
    react: [105, 65], cloudflare: [105, 185],
    cloudfront: [105, 320], lambda: [105, 455], search: [295, 310], budget: [295, 405], titan: [295, 500], s3: [295, 605],
    grim: [105, 745], judge: [295, 745], actions: [105, 885], tofu: [295, 885], sources: [105, 1015],
  },
};

/** A smooth line through the centres of the parts on a path. */
export function curve(layout: Layout, path: PartId[]): string {
  return path.slice(1).reduce((d, id, i) => {
    const [x1, y1] = layout.at[path[i]];
    const [x2, y2] = layout.at[id];
    const sideways = Math.abs(x2 - x1) > Math.abs(y2 - y1);
    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2;
    return `${d} C ${sideways ? `${mx} ${y1}, ${mx} ${y2}` : `${x1} ${my}, ${x2} ${my}`}, ${x2} ${y2}`;
  }, `M ${layout.at[path[0]].join(" ")}`);
}

/** The lines on the map: each pair of parts that talk to each other. */
export const LINKS: [PartId, PartId][] = [
  ["react", "cloudflare"], ["cloudflare", "cloudfront"], ["cloudfront", "lambda"], ["lambda", "titan"],
  ["lambda", "search"], ["lambda", "judge"], ["lambda", "s3"], ["sources", "actions"], ["actions", "grim"],
  ["actions", "titan"], ["actions", "s3"], ["actions", "lambda"], ["s3", "cloudfront"], ["actions", "tofu"],
  ["budget", "titan"],
];
