# The Reply

**Live site:** [thereply.news](https://thereply.news) · **With the interactive diagram:** [How I made this](https://thereply.news/?about)

## How it works

```mermaid
flowchart LR
  subgraph browser[Your browser]
    react[React app]
  end
  subgraph cf[Cloudflare]
    cloudflare[Cloudflare]
  end
  subgraph aws["Amazon Web Services (AWS)"]
    cloudfront[CloudFront]
    lambda[Lambda]
    titan["Amazon Bedrock (Titan)"]
    search[Vector search]
    s3[S3 storage]
    budget[Spending cut-off]
  end
  subgraph typesafe[TypeSafe]
    judge["System One models (Jev) as a judge"]
    grim[Grim filter]
  end
  subgraph github[GitHub]
    actions["GitHub Actions (CI)"]
    tofu["OpenTofu (Terraform)"]
  end
  subgraph publishers[Publishers]
    sources[Open news sources]
  end

  react --- cloudflare --- cloudfront --- lambda
  cloudfront --- s3
  lambda --- titan
  lambda --- search
  lambda --- judge
  lambda --- s3
  budget --- titan
  sources --- actions
  actions --- grim
  actions --- titan
  actions --- s3
  actions --- lambda
  actions --- tofu
```

## The idea

In this newspaper, you write your comment, then see the article. It's a fun way to get a surprise article that matches your mood. The articles are written by people and openly licensed. AI only helps to choose them.

## Why I built this

This is a fun creative project that allows me to explore and learn technologies and concepts about embeddings, vector search, cloud infrastructure and building with AI tools.

## Things I learned and used

### Learned

- How to integrate AI components in a runtime environment safely without compromising privacy, security or cost.
- Using AWS Bedrock with AWS Lambda and the differences between AWS Lambda and Cloudflare Workers.
- Finding an article on the same topic is not the same as finding a fitting reply.
- A benchmark is what tells a real improvement apart from noise.
- How to keep cloud costs as low as possible: pay only when code runs, search in memory and set a spending cut-off.

### Tech stack

- **Frontend:** React, TypeScript, Vite and atomic design
- **AWS:** Lambda, S3, CloudFront, Bedrock and Budgets
- **AI:** Titan embeddings, vector search and Jev as a judge
- **Tooling:** Docker, uv, OpenTofu, GitHub Actions and Claude Code

## Choosing an article

Vector search is great at finding the article most related to the comment. However, the article shown needs to be chosen so it's not just a topic match but also an article that the comment is suitable for. Hence, after vector search narrows down to 8 articles, a system-one model (Jev) is used to rank which articles are most suitable for the comment.

Jev is a general-purpose zero-shot classifier. As part of this project I explored writing a custom machine learning model that ranks which articles are best to display after vector search. However, after experimenting, it was not feasible. This is because training a custom-purpose classifier requires a dataset of real human comments on news articles which I do not have. So Jev was really useful as it does not require pre-training. It's also fast and cheap.

Adding a second judging layer after vector search increased the chances of getting a good pick from 45% to 66%.

## Getting here

Early on when starting the project, it was clear that a benchmark was needed to enable iterating through ideas to improve the search matching quickly. So I made a benchmark that runs 100 comments and judges whether they were a good match or not.

The local benchmark judging is done through an LLM. A deliberate choice was to not include an LLM at runtime. A system-one model does a good job at a much lower price.

As part of iterating, I tried a few things:

### Tagging what a comment is doing

Labels such as opinion, funny or personal moved the chances of getting a good pick from 41% to 42%: noise. It also makes the articles chosen very predictable and focuses on a small subset.

### Penalising articles that match everything

There was little to fix, since the first picks were already varied, and the changes were within noise.

### Blending headlines into the search

No gain over using the article text alone, so the simpler index stayed.

## How I used AI tools

I have used Claude Code to assist with code writing. I instructed it on what needs to be implemented and investigated the code it produced. I gave it directions on architecture, such as which components to use and how they should work, and on code structure, such as using atomic design for the frontend.

I checked the results with a benchmark for the matching, and with automated tests that run in GitHub Actions (CI) before anything is deployed.

## Cost and privacy

### Cost

No server sits waiting for readers. The budget is five dollars a month, with an automatic cut-off.

### Privacy

Your comment is not posted, saved or logged by this site. It is turned into numbers on Amazon Bedrock, and it is sent with the candidate headlines and openings to TypeSafe, whose model picks the reply. The list of stories you have seen stays in your own browser. Visits are counted with Cloudflare Web Analytics.

## Content and licences

- **[Wikinews](https://en.wikinews.org):** CC BY 2.5, or public domain for stories before 25 September 2005.
- **[Global Voices](https://globalvoices.org):** CC BY 3.0. Reposts from partners are marked, as their terms may differ.
- **[The Conversation](https://theconversation.com):** CC BY-ND 4.0, unedited text with its page view counter. Only photos with a free licence of their own are shown.

Every story names its source and licence and links to the original.

The code is MIT licensed (see [LICENSE](LICENSE)). The articles keep their own licences, and the article data is not part of this repository.

---

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node.

```bash
cp .env.example .env                       # fill in what you need
cd code
docker compose up -d db                    # Postgres + pgvector
uv run python -m ingest.wikinews           # about 15 minutes
uv run python -m ingest.globalvoices       # about 5 minutes
docker compose up --build                  # hot reload at http://localhost:5173
```

The Conversation comes from its Atom feeds: run `python3 scripts/fetch_conversation.py`, then in `code/` run `ingest.conversation`, `ranking.score_extra --source theconversation` and `embed.bedrock --source theconversation` with `uv run python -m`.

Scoring the articles (the "famous or fun" ranking and the grim filter) needs a TypeSafe key: see `code/ranking/` and [docs/design.md](docs/design.md).

Back up or restore the local database (it holds the paid-for scores):

```bash
code/scripts/db.sh backup       # writes data/backups/newspaper-<time>.dump
code/scripts/db.sh restore FILE # replaces the database, asks first
```

`docker compose up` reloads the API and the site when you save. To run them outside Docker:

```bash
cd code
uv run uvicorn api.main:app --port 8010 --reload
cd web && npm install && npm run dev
```

The dev database password in `docker-compose.yml` is public and the port is bound to localhost only. Do not reuse it anywhere real.

Pushing to `main` tests and deploys the site with GitHub Actions. See [docs/infra-aws.md](docs/infra-aws.md) for the AWS setup and [docs/rebuild-data.md](docs/rebuild-data.md) to rebuild the data and the setup from scratch.

## Code layout

All source code is in `code/`. Docs are in `docs/`.

- `ingest/` downloads and cleans articles into Postgres.
- `ranking/` scores every article once with [TypeSafe](https://typesafe.ai)'s Jev model. The ranking is computed in code from those answers.
- `api/` is a small FastAPI app.
- `web/` is React and TypeScript with atomic design.
- `lambda_app/` is the API that runs on AWS; `infra-aws/` (repo root) declares the AWS resources.

## Reply benchmark

From `code/`, compare four ranking policies on 120 synthetic remarks using the saved local grades and vectors. The command runs offline and prints the share of first picks accepted by both judges.

```bash
uv run --offline --no-project --python 3.12 --with numpy python -m benchmark
```

See [setup, results and blind reader review](docs/benchmark.md).
