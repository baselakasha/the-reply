# Reply quality benchmark

Run from `code/` after setting up the local data and caching Python 3.12 and NumPy.

```bash
uv run --offline --no-project --python 3.12 --with numpy python -m benchmark
```

The command retrains the reranker and compares four policies on the same
saved candidates. It runs offline and replaces the report in
`data/benchmark/learned/`. First pick measures how often both judges give
the chosen article at least 3/5. For random policies this is an expected
rate. Top-eight coverage counts remarks with at least one such article in
the first eight. Neither metric measures live reader satisfaction.

The local data is outside Git. To replay an existing run, restore these
files under `data/` from the same run.

- `reader_comments/comments.jsonl`
- `benchmark/summaries/original.npz` and `benchmark/replies/reader_comments.npz`
- `benchmark/remarks/{matches.json,results.json,queries.npz}`

## Comments-only benchmark

The current set in `code/benchmark/remarks.json` contains 15 synthetic remarks
in each of eight categories. Use opinions, complaints, observations, hot takes,
frustrations, sarcasm, beliefs and reactions. Exclude questions, search phrases,
topic requests and instructions to the newspaper. A short reaction can be a
valid input even when too little context is available for a good reply.

To refresh the article index, start with the [local database and export](rebuild-data.md).
Run `uv run python -m benchmark.remarks --prepare-articles` from `code/` after
each export. This writes the headline and first 1,800 characters of each
article to `data/benchmark/remarks/articles.json`. If this file is absent,
the embedding command reuses the existing `summaries/original.npz` matrix.

Cache BGE Small once if it is missing. This step downloads model files.

```bash
export HF_HOME="$PWD/../data/benchmark/hf"
uv run --no-project --python 3.12 --with 'transformers<5' --with torch --with numpy python -c 'from huggingface_hub import snapshot_download; snapshot_download("BAAI/bge-small-en-v1.5", allow_patterns=["*.json","vocab.txt","model.safetensors"])'
```

Run `uv run python -m ranking.reader_comments` to export the generated
phrases from cache. Adding `--run` there generates missing phrases at a cost.
Then rebuild the rankings, check grading coverage and optionally audit the phrases.

```bash
export HF_HOME="$PWD/../data/benchmark/hf"
uv run --no-project --python 3.12 --with 'transformers<5' --with torch --with numpy python -m benchmark.embed_replies
uv run python -m benchmark.remarks
uv run --no-project --python 3.12 --with numpy python -m benchmark.phrase_audit
```

The last two commands work offline. Add `--run` to `benchmark.remarks` to allow both Jev and DeepSeek to
score missing pairs, which costs money. A new rubric means new cache keys.
Both see the original remark and article headline plus the first 150 words.
Neither sees a search score, generated phrase, category or other judge's grade.
DeepSeek returns a grade and explanation, while Jev returns an expected grade
and confidence. The scale is shared but their score distributions can differ.

Look in `data/benchmark/remarks/` for rankings, individual scores, metrics,
the searchable report and generated phrase audit. Only the 120 test remarks
were replaced. The three generated-comment indexes still use the original
five phrases per article, including a deliberately generated question.
The audit counts question marks and checks which phrase supplied each best
similarity. It also reranks the same articles offline without question-mark
phrases to count changes to the first article and the top eight. When all top-eight pairs have grades, the audit
compares coverage using those saved grades. Punctuation alone cannot identify all requests.

Both the input set and scoring criteria changed. Compare indexes within this
run. Differences against the historical results cannot isolate a model change.

## Learned reranker

After grading, rerun the offline comparison above. Open `data/benchmark/learned/report.html` for the
held-out examples. The same folder contains per-comment predictions in
`results.json`, aggregate and category results in `metrics.json` and the final
all-data coefficients in `model.json`. Only held-out predictions count toward metrics.

Each fold holds out three remarks from each category. The training pool includes
the union of all four indexes. Within each remark, the preferred article has a
higher mean grade plus one point per passing judge and one extra for consensus.
Skip gaps of 0.25 or less. Weight by the gap, doubling the weight when both
judges prefer the winner. Sample up to 1,024 comparisons per remark with a fixed
seed and give each informative remark equal total weight. Fit regularised
logistic regression on scaled feature differences. Inference needs the blended
similarity, mean similarity to the archive, headline, opening and generated
phrases. Serving those features for 50 candidates would require a separate
Worker integration and storage review.

All methods use the same local blended ranking. Apply the first-visit cutoff
of 0.40 and wide margin of 0.15. The original weighted policy uses its usual
top eight and 0.05 margin. The alternative random policy applies softmax to
the top three learned scores. Repeat selection skips seen articles, avoiding
the last one when the pool is exhausted and alternatives exist.

On 120 remarks the reranker and highest similarity each delivered 19 replies
accepted by both judges. Eight wins offset eight losses. The reranker improved
top-eight coverage from 44 to 50 but missed the 25% first-pick target.
The 95% paired bootstrap interval for the first-pick difference was −6.7 to
+6.7 percentage points. The judges provide proxy labels for conversational
quality. The benchmark does not measure actual reader preferences.

## Blind reader review

From `code/`, run `.venv/bin/python -m benchmark.reader_review --serve` after
building the learned benchmark. Open http://127.0.0.1:8741 and choose A, B
or neither. Skipping leaves a comparison pending. Saved decisions resume from
the first unanswered remark. Use Back to revise a pick. The server writes
`data/benchmark/reader-review/votes-<version>.json`. The version identifies
the exact articles, ordering and grades. The standalone index.html uses
separate browser storage, so export a copy when using that version.

Three remarks per category include one disagreement between judges, one
between pickers and one archive example or alternative from the judged pool.
The eight judge disagreements pit the highest Jev-only pass against a strong
DeepSeek-only pass. The eight picker comparisons use held-out predictions.
Five additional examples compare the first result with a high-scoring
alternative. Three handpicked examples revisit the cat, museum and four-day
week. Article sides are shuffled. Results appear after all choices.
Treat these as editorial preferences on a deliberately selected set. Some
handpicked articles were outside the graded pool. Readers can also see more
of the article than the judges did.

## Pool and margin experiments (18 Dec 2026)

Run from `code/`: `uv run python -m ranking.score_reply --run` (Jev, three new questions for the 18,062 light
articles, $0.50), `uv run python -m benchmark.pool_export`, the torch command with `python -m benchmark.pool_embed`,
then `uv run python -m benchmark.pool_eval --run`. They compare three pools on the same 120 remarks, grading each
pool's top eight with both judges.

| Pool | First pick passes both judges | Any of the first eight passes both |
|---|---:|---:|
| Live index (12,450, ranked by fame) | 14.2% | 32.5% |
| 12,500 best by reply-worthiness (`ranking.questions.reply_rank`) | 11.7% | 32.5% |
| All 18,062 light articles | 10.8% | 31.7% |

Re-picking the index did not help, so the live index is unchanged. The pool problem is the content (2005 to 2010
wire news and Global Voices), not which of these articles are indexed. The judges also do not track the reader
votes (`benchmark.strict`: a stricter prompt separated the 11 picked articles from the 24 rejected ones 59% of the
time, Jev 63%, DeepSeek 53%), so treat all of these numbers as rough.

Margin: replaying the live pool's graded top eight, the share of first picks that pass both judges was 14.2% at
`MATCH_MARGIN` 0, 11.2% at 0.01, 10.3% at 0.02, 9.1% at 0.05 and 7.6% at 0.08. `MATCH_MARGIN` is now 0, so the best
match is always shown first. Repeat comments still vary, because seen stories are skipped.

## Atomic judge questions (18 Dec 2026)

`python -m benchmark.atomic` compares atomic yes/no judge questions with the reader votes. "Is the main subject of the comment
also the main subject of the article?" ranked picked articles above rejected ones 74% of the time (the old reply score: 63%) and,
used to pick among the first eight, lifted DeepSeek's pass rate for the first article from 37.5% to 64.2%. It needs the comment at
request time, so it is not used in production.

## Headline and content blend (18 Dec 2026)

Each article's stored vector would be `normalize(w * headline + (1 - w) * content)`, so production keeps one vector per article.
Run from `code/`: `uv run python -m benchmark.pool_export`, the torch command with `python -m benchmark.headline_embed`, the numpy
command with `python -m benchmark.headline_rank`, then `uv run python -m benchmark.headline_eval --run`. The live index, 120 remarks,
top three graded with the main-subject question and DeepSeek:

| Headline weight | Main subject passes (first pick) | DeepSeek passes (first pick) | DeepSeek passes (top three) |
|---:|---:|---:|---:|
| 0 (today) | 20.0% | 40.8% | 36.9% |
| 0.15 | 18.3% | 43.3% | 37.5% |
| 0.30 | 15.0% | 40.8% | 35.8% |
| 0.50 | 12.5% | 40.8% | 33.1% |
| 0.80 | 13.3% | 39.2% | 30.6% |
| 1.0 (headline only) | 12.5% | 39.2% | 30.3% |

More weight on the headline did not help: the main-subject pass rate fell as it rose, and a light 0.15 weight is within the noise.
The embedding keeps today's content-only vector.

## Embedding adapter trained on judge labels (18 Dec 2026)

An article vector `a` becomes `normalize((I + W) a)`, computed once offline, so Vectorize and the Worker stay unchanged. Steps, from `code/`:
`benchmark.adapter_data` (torch environment: 1,500 remark-like generated reader comments, 12 candidates each from the live index, leaving out the
article each was written for), `benchmark.adapter_judge --run` (main-subject questions, 17,112 pairs, about $0.47),
`benchmark.adapter_train` (torch environment: W from pairwise ranking, weight decay to stay near the original vectors, a fifth of the comments held
out), then `benchmark.headline_eval --matches <path to adapter/matches.json> --run` on the 120 remarks.

Held-out training comments, reranking the same 12 candidates: first-pick main-subject score 0.23 to 0.34 (best possible 0.45).
Over the whole index on the 120 remarks (top three graded):

| | Main subject passes (first pick) | DeepSeek passes (first pick) | DeepSeek passes (top three) |
|---|---:|---:|---:|
| Today's vectors | 20.0% | 40.8% | 36.9% |
| Adapter, decay 0.01 | 26.7% | 43.3% | 35.6% |
| Adapter, decay 0.1 | 23.3% | 41.7% | 37.2% |

The gain shows on the judge it was trained on and nearly vanishes on the independent one (DeepSeek), so it is not shown to help.
Not deployed.

## Comment-to-comment lookup (18 Dec 2026)

Match a remark to the nearest judged training comment and serve the article the main-subject judge liked best for it
(`benchmark.comment_lookup`, then `benchmark.headline_eval --matches <path to adapter/lookup_matches.json> --run`). It was worse than today's search:
DeepSeek passes on the first pick fell from 40.8% to 24.2% (k=1), and the cat comment returned a Sydney commuter story.
Similar-sounding comments are about different things, so the article the judge liked for one does not carry over. Not deployed.

## After the cosine step: hubness and cheap features (18 Dec 2026)

Worker path read end to end (`worker/src/entry.py`): embed the comment, Vectorize top 8, drop anything more than 0.15 below the best, `choose()` (best first, then unseen).
The only information at that step is the score and the article's metadata.

- **Hub penalty** (`benchmark.hub_rank`): rank by cosine minus a weight times each article's mean similarity to its 10 closest reader-like comments.
  First picks were already varied (110 distinct of 120), so there is little to fix. Weight 0.5 gave DeepSeek passes 44.2% against 40.8%, but 0.25, 0.75 and 1.0
  gave 41.7%, 40.0% and 38.3%: noise.
- **Cheap features** (`benchmark.feature_signal`, 1,500 comments, 12 candidates each): within a comment, cosine correlates +0.25 with the main-subject label, word overlap with the
  headline +0.15.  A least-squares blend of cosine, overlap, source and length gives a held-out first-pick label of 0.272 against 0.269 for cosine only
  (best possible 0.46). Nothing cheap beats cosine. Not deployed.

## Speech-act facets (18 Dec 2026)

Tag what a text is doing, not what it is about: personal, opinion, news_event, funny, everyday (`benchmark.facets --run`, Jev Nouls, 3,070 articles and
1,546 comments, about $0.11). A ridge classifier on the comment embedding predicts the comment's facets (held-out correlation with Jev 0.64 to 0.84), so nothing is called at request time.
`benchmark.facet_test` fits cosine plus article facets plus article x comment facet interactions against the main-subject label, then reranks the top 8.
Held-out training comments: first-pick label 0.242 against 0.232 for cosine only (best possible 0.447). On the 120 remarks the first pick changed for 49 and passed
main subject 21.7% against 20.0%, DeepSeek 41.7% against 40.8% (top three 37.2% against 36.9%). That is within noise. Not deployed.

## Article track record from the judge, used at tune time (18 Dec 2026)

`benchmark.article_prior`: for each article, the mean of (main-subject label minus the comment's average) over the training comments where it was a candidate,
shrunk towards 0 (2 pseudo-observations). It is a fixed number per article, so production would store it as vector metadata and add `weight * 0.1 * prior` to the cosine.
Held-out training comments, first-pick label: 0.232 (cosine) to 0.257 / 0.283 / 0.290 at weights 1 / 2 / 4 (best possible 0.447).
On the 120 remarks, 72% of top-8 candidates had a track record. First pick passes DeepSeek 40.8% (cosine) against 47.5% / 45.8% / 47.5% / 42.5% at weights 1 / 2 / 4 / 8;
main subject 20.0% against 21.7% / 22.5% / 24.2% / 18.3%; top three DeepSeek 36.9% against 38.1% / 36.9% / 37.5% / 36.7%.
Gains of about 6 points on the first pick, in the same direction on both test sets, but within what 120 remarks can resolve. Median 1 judged comment per article, so more training comments
should sharpen it. Not deployed.

## Judge at request time, end to end (18 Dec 2026)

The Worker has an optional judge (setting `JUDGE`, off by default; needs the secret `TYPESAFE_API_KEY`). With it on, the Worker asks Vectorize for the top 8 with metadata
(the metadata now holds each article's 150-word `opening`, so no R2 reads), sends the comment and each unseen candidate's headline and opening to Jev in parallel
(`main_subject` and `same_area_only`, the same questions as `benchmark.atomic.PICK_QUESTIONS`), and shows the one with the highest `main_subject * (1 - 0.5 * same_area_only)`
(a tie goes to the higher cosine). A failed, non-200 or slow call (3 s) drops that candidate; if none is left the cosine pick is used. The comment then leaves Cloudflare for api.typesafe.ai.

Measured through `wrangler dev` (remote Workers AI, Vectorize and R2; judge on), 120 remarks, the 113 the site answers (`benchmark.live_eval`, then `benchmark.headline_eval --depth 1`):

| First article shown | Cosine only (offline) | Cosine only (live Worker) | Judge on (live Worker) |
|---|---:|---:|---:|
| DeepSeek rates it 3 or above | 41.6% | 45.1% | **66.4%** |
| Main-subject question passes (the judge's own measure) | 20.4% | 19.5% | 45.1% |

Time per request, one at a time from a laptop: median 1.02 s without the judge, 1.32 s with it (90th percentile 1.58 s). Cost about $0.0005 a comment.
The first article changed for 86 of 113 remarks. Not yet live: switching it on means `wrangler secret put TYPESAFE_API_KEY` and `"JUDGE": "true"` in `wrangler.jsonc`.
Rebuilding the index now needs `wrangler vectorize upsert` (or a fresh insert) of `embed.export_articles` output, which includes the opening.

### How many candidates to judge (18 Dec 2026)

`benchmark.depth_top` (numpy), `benchmark.depth_test --run`, `benchmark.headline_eval --matches .../depth_matches.json --depth 1 --run`. Best of the first K by pick score, 120 remarks, 1,093 extra pairs (about $0.03):

| Judged | DeepSeek rates the first article 3 or above | Main-subject question passes |
|---:|---:|---:|
| 1 (cosine only) | 40.8% | 20.0% |
| 4 | 60.8% | 35.0% |
| 8 (live) | 66.7% | 41.7% |
| 12 | 66.7% | 50.8% |
| 20 | 69.2% | 54.2% |

Past 8 the independent judge barely moves (+2.5 points, three remarks), while the judge's own measure keeps rising, which is partly the judge agreeing with itself.
Vectorize returns at most 20 with metadata. Judging 20 costs 2.5 times as much per comment, and `MATCH_WIDE_MARGIN` (0.15) would have to be widened too.

### Can the judge be improved? (18 Dec 2026)

`benchmark.judge_variants --run` (2,010 requests, about $0.08). Other questions and other article text, scored on your 24 blind votes (35 items) and on the top 8 of the 120 remarks
(960 pairs, picking the best of 8 and asking DeepSeek, which did not choose, whether it is 3 or above). Article text of 150 words (live):

| Score | Votes: picked above rejected | Pairs won | Pick passes DeepSeek | AUC vs DeepSeek |
|---|---:|---:|---:|---:|
| Current (main_subject, minus same-area) | 72% | 9/11 | 62.5% | 87% |
| main_subject alone | 73% | 9/11 | 60.0% | 86% |
| reads_as_reply | 65% | 8/11 | 64.2% | 91% |
| same_situation | 61% | 8/11 | 66.7% | 90% |
| in_headline | 73% | 7/11 | 61.7% | 86% |
| main + bears_on mean | 72% | 7/11 | 69.2% | 91% |
| mean of main, reply, situation | 68% | 8/11 | 69.2% | 91% |
| mean of all five | 69% | 8/11 | 69.2% | 92% |

Averaging two or more questions picks about 7 points more articles that DeepSeek likes, and ties the current score on the votes (72%, where one vote is about 3 points).
400 words of article instead of 150 was no better. The votes are 35 items and DeepSeek agreed with them only 53% of the time, so neither number is firm.

Reply-feel questions (second run; Jev answers vary by a couple of points between runs). Written from the benchmark rubric ("slide the article across the table as your entire reply; a topic match alone is insufficient"):
`fitting_reply` (would the writer feel it is a fitting reply), `more_than_topic` (connected by more than a shared topic), `shows_the_point` (the events show what the comment points at).

| Score | Votes: picked above rejected | Pick passes DeepSeek | AUC vs DeepSeek |
|---|---:|---:|---:|
| Current (main_subject, minus same-area) | 70% | 64.2% | 87% |
| fitting_reply | 63% | 66.7% | 91% |
| more_than_topic | 63% | 66.7% | 89% |
| mean of the three reply-feel questions | 62% | 66.7% | 92% |
| mean of all five questions | 69% | 70.0% | 92% |

DeepSeek grades with the reply rubric, so it prefers reply-feel questions by construction. Your votes preferred the main-subject question (all candidates were already close in topic).
35 votes cannot separate 70% from 63%.

### Live judge changed to five questions (18 Dec 2026)

The Worker now asks `main_subject`, `bears_on`, `fitting_reply`, `more_than_topic` and `shows_the_point` (`benchmark.judge_variants.LIVE_QUESTIONS`; a test keeps the Worker's copy identical) and
shows the candidate with the highest average answer (a tie goes to the higher cosine). Two of the five are about the subject, three about whether the article reads as a reply.
On the 35 votes and the 960 top-8 pairs it scored 69% and 69.2% (the earlier two-question score: 70% and 64.2%); not re-measured end to end.

### "Nothing matched" is decided by the judge (18 Dec 2026)

Typing "thats boring" returned "Nothing matched": the best Vectorize score was under the 0.40 cutoff. The cosine cannot tell a short reaction from gibberish
(`benchmark.gate_test`: both about 0.55 to 0.63), and the live site gave an article to "asdkjh qwe zxcv" while refusing "Well, that's typical."
The judge's best average over the top 8 does separate them: gibberish 0.05 to 0.31 (6 of 10 under 0.20), 15 short reactions 0.35 to 0.90, 120 remarks with 6 under 0.20.
With the judge on, the Worker now answers no match only when the best average is under `JUDGE_MIN` (0.2): about as many real remarks refused as before (6 of 120 against 7),
4 of 10 gibberish strings let through (10 of 10 before), every short reaction answered. If every judge call fails, the cosine cutoff applies as before.
Live, with the five-question judge: 67.3% of first articles rated 3 or above by DeepSeek (cosine only 45.1%), median 1.23 s per request, no server errors in 120 requests.

Repeating a comment: the judge first skipped seen articles, so after six bee articles "This is why we need to protect the bees" got "Nothing matched". It now judges seen candidates too. The best unseen
candidate at or above `JUDGE_MIN` wins; failing that the best seen one is repeated (not the one shown last); only if nothing reaches the floor is it no match.
