// The words inside the interactive diagram. Everything else on the page is in howIMadeThisPaper.md, next to this file.
//
//  - Keep the labels before the quotes (name:, why:, and so on) and the commas at the ends of lines.
//  - To use a double quote inside a sentence, write it as \"
//  - Keep the names of the boxes on the map short (about three short lines), or they will not fit.
//  - Check numbers against the code and docs/benchmark.md.

// ---------------------------------------------------------------- The diagram

/** The line under the map, and the headings in the panel that opens when a box is clicked. */
export const MAP_TEXT = {
  hint: "Point at a part to see what it talks to. Click it to see why it is there.",
  does: "What it does",
  why: "Why this one",
  tradeoff: "The trade-off",
};

/** The title bar of each coloured area. */
export const AREA_NAMES = {
  browser: "Your browser",
  cloudflare: "Cloudflare",
  aws: "Amazon Web Services (AWS)",
  typesafe: "TypeSafe",
  github: "GitHub",
  publishers: "Publishers",
};

export interface Part {
  /** On the box. */
  name: string;
  /** One line, shown when the box is pointed at. */
  what: string;
  /** The three answers shown when the box is clicked. */
  does: string;
  why: string;
  tradeoff: string;
}

/** The boxes on the map. */
export const PARTS = {
  react: {
    name: "React app",
    what: "The newspaper you are reading.",
    does: "Takes your comment and lays the article out as a front page, a long read or a short story, depending on its length and photos.",
    why: "React and TypeScript with small, reusable pieces (atoms, molecules, organisms), so each layout can be tested on its own.",
    tradeoff: "No component library. The newspaper look is hand-written CSS, which is more work and looks like nothing else.",
  },
  cloudflare: {
    name: "Cloudflare",
    what: "Looks after the domain name and keeps bots out.",
    does: "Answers for thereply.news and passes real visitors on to AWS.",
    why: "The domain was already there and its bot protection is free.",
    tradeoff: "It puts two companies in the path of a request. The rest of the project moved to AWS.",
  },
  cloudfront: {
    name: "CloudFront",
    what: "Amazon's network of servers close to readers.",
    does: "Serves the site's files and forwards requests for stories to the API, adding a secret header so the API can refuse anyone who goes around it.",
    why: "One address for the site and the API, so the browser needs no cross-site rules.",
    tradeoff: "Every release has to tell it to drop its old copies.",
  },
  lambda: {
    name: "Lambda",
    what: "The API: code that only runs when someone asks.",
    does: "Turns a comment into numbers, finds the closest articles, lets the judge choose and returns the story.",
    why: "A hobby newspaper is idle most of the time, and Lambda costs nothing while idle.",
    tradeoff: "The first request after a quiet spell is slower while it wakes up and loads the index.",
  },
  titan: {
    name: "Amazon Bedrock (Titan)",
    what: "The Titan embeddings model on Amazon Bedrock, which turns text into numbers for its meaning.",
    does: "Gives your comment, and each article, a list of 512 numbers. Texts about similar things get similar numbers.",
    why: "It runs inside the same AWS account, needs no server and costs a tiny fraction of a cent per comment.",
    tradeoff: "Its scores cannot tell a short, real reaction from keyboard mashing, so a second model has to decide what counts as a match.",
  },
  search: {
    name: "Vector search",
    what: "Runs inside Lambda and finds the closest articles without a vector database.",
    does: "Compares your comment's numbers with every article's at once and keeps the best eight.",
    why: "With a few thousand articles this is one matrix multiplication. A vector database would add a bill and another thing to run.",
    tradeoff: "The index travels inside the Lambda package, which caps the collection at about 12,000 articles.",
  },
  judge: {
    name: "System One models (Jev) as a judge",
    what: "A second model that asks: would this article be a fitting reply?",
    does: "TypeSafe's Jev reads your comment beside each of the eight candidates, answers five yes-or-no questions about each and picks the best. If nothing scores well, you are told nothing matched.",
    why: "In tests run before the move to AWS, the share of first picks an independent AI grader accepted rose from 45% to 66%.",
    tradeoff: "Your comment leaves AWS to be judged, and each reply takes about a third of a second longer.",
  },
  s3: {
    name: "S3 storage",
    what: "Where the articles, the index and the site's files live.",
    does: "Holds one small file per article, ready to send.",
    why: "Articles are read far more often than they change, so plain files are enough and there is no database to pay for.",
    tradeoff: "No queries in production. Anything that needs one happens offline, before upload.",
  },
  sources: {
    name: "Open news sources",
    what: "Wikinews, Global Voices and The Conversation.",
    does: "Supply real, human-written stories under licences that allow republishing with credit.",
    why: "The idea only works if the article is real. AI helps choose it and never writes it.",
    tradeoff: "Open licences mean a smaller and often older library than a commercial newsroom's.",
  },
  grim: {
    name: "Grim filter",
    what: "Keeps death and violence off the page.",
    does: "Asks of each new article whether it is a grim story. Only clearly light ones are published.",
    why: "A newspaper that answers a passing remark should not answer it with a tragedy.",
    tradeoff: "It reads only the opening, so it sometimes drops a good story and can miss a dark turn later on.",
  },
  actions: {
    name: "GitHub Actions (CI)",
    what: "The robot that tests, releases and imports.",
    does: "Runs the tests and ships every change to main, and once a day fetches new articles.",
    why: "It signs in to AWS with a short-lived token (OIDC), so no cloud password is stored in GitHub.",
    tradeoff: "A scheduled job can start late, and GitHub pauses it in a public repository left quiet for 60 days.",
  },
  tofu: {
    name: "OpenTofu (Terraform)",
    what: "The cloud setup, written down as code. OpenTofu is the open-source fork of Terraform.",
    does: "Creates the storage, the function, the network and the permissions, each job with only the rights it needs.",
    why: "The whole thing can be rebuilt from the repository, and every change can be reviewed first.",
    tradeoff: "Changes to the setup are applied by hand, on purpose.",
  },
  budget: {
    name: "Spending cut-off",
    what: "Switches the paid AI off before the bill grows.",
    does: "When 80% of a five dollar monthly budget is spent, AWS blocks the embedding model automatically.",
    why: "A public site can be abused, and a surprise bill is the worst way to find out.",
    tradeoff: "Billing data can be a day late, so it limits the damage without making it impossible.",
  },
} satisfies Record<string, Part>;

export type PartId = keyof typeof PARTS;
