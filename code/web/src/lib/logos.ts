// Logos and brand colours for the system map. The logos belong to their owners and only name the services.
// Sources: Simple Icons (CC0), AWS Architecture Icons, Lucide (ISC).
import awsBedrock from "../assets/logos/aws-bedrock.svg";
import awsBudgets from "../assets/logos/aws-budgets.svg";
import awsCloud from "../assets/logos/aws-cloud.svg";
import awsCloudfront from "../assets/logos/aws-cloudfront.svg";
import awsLambda from "../assets/logos/aws-lambda.svg";
import awsS3 from "../assets/logos/aws-s3.svg";
import cloudflare from "../assets/logos/cloudflare.svg";
import funnel from "../assets/logos/funnel.svg";
import gavel from "../assets/logos/gavel.svg";
import github from "../assets/logos/github.svg";
import githubActions from "../assets/logos/githubactions.svg";
import globe from "../assets/logos/globe.svg";
import newspaper from "../assets/logos/newspaper.svg";
import opentofu from "../assets/logos/opentofu.svg";
import react from "../assets/logos/react.svg";
import search from "../assets/logos/search.svg";
import type { AREA_NAMES, PartId } from "../content/howIMadeThisPaper";

/**
 * A glyph on a tile. With `ink`, the one-colour glyph is painted that colour on a `tile` background; without it the file
 * is a finished, coloured icon (the AWS ones) and is shown as it is.
 */
export interface Logo { src: string; ink?: string; tile?: string }

const WHITE = "#fff";

export const PART_LOGOS: Record<PartId, Logo> = {
  react: { src: react, ink: "#61dafb", tile: "#20232a" },
  cloudflare: { src: cloudflare, ink: WHITE, tile: "#f38020" },
  cloudfront: { src: awsCloudfront },
  lambda: { src: awsLambda },
  titan: { src: awsBedrock },
  search: { src: search, ink: WHITE, tile: "#ed7100" }, // runs inside the Lambda function
  s3: { src: awsS3 },
  budget: { src: awsBudgets },
  judge: { src: gavel, ink: WHITE, tile: "#1f6560" },
  grim: { src: funnel, ink: WHITE, tile: "#1f6560" },
  actions: { src: githubActions, ink: WHITE, tile: "#2088ff" },
  tofu: { src: opentofu, ink: "#ffda18", tile: "#181717" },
  sources: { src: newspaper, ink: WHITE, tile: "#48692b" },
};

/** An area of the map: its frame and tint, its title bar, and the logo on the bar. */
export interface Area { frame: string; bar: string; text: string; logo: Logo }

export const AREAS = {
  browser: { frame: "#4a4038", bar: "#4a4038", text: WHITE, logo: { src: globe, ink: WHITE } },
  cloudflare: { frame: "#f38020", bar: "#f38020", text: "#1c1814", logo: { src: cloudflare, ink: "#1c1814" } },
  aws: { frame: "#ff9900", bar: "#232f3e", text: WHITE, logo: { src: awsCloud } },
  typesafe: { frame: "#1f6560", bar: "#1f6560", text: WHITE, logo: { src: gavel, ink: WHITE } },
  github: { frame: "#181717", bar: "#181717", text: WHITE, logo: { src: github, ink: WHITE } },
  publishers: { frame: "#48692b", bar: "#48692b", text: WHITE, logo: { src: newspaper, ink: WHITE } },
} satisfies Record<keyof typeof AREA_NAMES, Area>;
