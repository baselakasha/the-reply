<!--
  This file is the page "How I made this paper". Edit it and save.

  # Title               the name of the page and of the tab at the bottom of the screen (one of these)
  ## Heading            starts a section, and adds it to the contents on the left
  ### Small heading     a heading inside a section
  A line of text        a paragraph (leave an empty line between paragraphs)
  - An item             a bulleted list
  **bold**              bold text
  [words](https://...)  a link
  [diagram]             on a line of its own: the interactive diagram goes here

  Add, delete or move whole sections as you like. The words inside the diagram are in howIMadeThisPaper.ts.
-->

# How I made this 

## How it works

[diagram]


## The idea

In this newspaper, you write your comment, then see the article. It's a fun way to get a surprise article that matches your mood.
The articles are written by people and openly licensed. AI only helps to choose them.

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

Your comment is not posted, saved or logged by this site. It is turned into numbers on Amazon Bedrock, and it is sent with the candidate headlines and openings to TypeSafe, whose model picks the reply. The list of stories you have seen stays in your own browser. Visits are counted with Matomo on my own server, without cookies.


## Content and licences

- **Wikinews:** CC BY 2.5, or public domain for stories before 25 September 2005.
- **Global Voices:** CC BY 3.0. Reposts from partners are marked, as their terms may differ.
- **The Conversation:** CC BY-ND 4.0, unedited text with its page view counter. Only photos with a free licence of their own are shown.

Every story names its source and licence and links to the original.

Logos on the map belong to their owners and are only used to name their services. Icons come from Simple Icons, the AWS Architecture Icons and Lucide (ISC licence).
