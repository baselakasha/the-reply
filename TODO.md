# To do

- [ ] Add dependency security scanning, for example Dependabot and an audit step in the deploy workflow. Fail the build on serious known vulnerabilities. {cm:2026-12-15}

- [x] Add unit tests for the Worker's picking logic, the front end and the data scripts. Run them in the deploy workflow before anything is deployed. {cm:2026-12-15}

- [x] Add analytics. Done with Cloudflare Web Analytics (visits) and Workers Analytics Engine (activity) instead of Umami, see `docs/analytics.md`. Never sends the comment. {cm:2026-12-16}

- [x] Add a domain name for the site instead of the workers.dev address. Point it at the Worker and update the `SITE_URL` variable in GitHub. {cm:2026-12-16}

- [ ] Make matching fit as a reply, not just by topic. Build a test set of about 50 comments first, then embed likely reader replies for each article.

- [x] Change the banner and the comment box wording so they sound like a comment. They still say "Say how you feel first." and "Mood, mutter or topic…". {cm:2026-12-16}

- [ ] Build the well-known fallback list (`meta/wellknown.json` in R2). The "nothing matched" page shows a random story until then.

- [ ] Fix ranking, for example a fame floor and weighting by rank. Tried 18 Dec: re-picking the index by reply-worthiness did not help (see `docs/benchmark.md`). The remaining lever is new content that reads like everyday life, which needs approved samples first.
