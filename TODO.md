# To do

- [ ] Add OpenTofu for the R2 bucket and the Vectorize index, which are created by hand today. Decide where the state lives.
- [ ] Add dependency security scanning, for example Dependabot and an audit step in the deploy workflow. Fail the build on serious known vulnerabilities.
- [ ] Add unit tests for the Worker's picking logic, the front end and the data scripts. Run them in the deploy workflow before anything is deployed.
- [ ] Add Umami analytics to the web app. Track page views only, and never send the comment.
- [ ] Add a domain name for the site instead of the workers.dev address. Point it at the Worker and update the `SITE_URL` variable in GitHub.
- [ ] Make matching fit as a reply, not just by topic. Build a test set of about 50 comments first, then embed likely reader replies for each article.
- [ ] Change the banner and the comment box wording so they sound like a comment. They still say "Say how you feel first." and "Mood, mutter or topic…".
- [ ] Build the well-known fallback list (`meta/wellknown.json` in R2). The "nothing matched" page shows a random story until then.
- [ ] Fix ranking, for example a fame floor and weighting by rank.
- [ ] Make the local FastAPI `/api/match` do real matching instead of a random pick.
