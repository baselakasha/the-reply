# Reply quality baseline

On 17 December 2026 we tested 20 synthetic comments against the live Cloudflare
Vectorize index and the local export. See the [run instructions](../README.md#reply-benchmark).

| Metric | Local cosine | Production Vectorize |
|---|---:|---:|
| Mean score of closest article | 1.52 | 1.74 |
| Expected score of weighted pick, qualifying comments only | 1.45 | 1.37 |
| Mean best score among ten | 2.64 | 2.56 |
| Good reply at rank one | 1/20 | 1/20 |
| Good reply among first eight | 8/20 | 6/20 |
| Good reply among ten | 8/20 | 6/20 |
| Below the match threshold | 0/20 | 5/20 |

Jev 1.14.0 scored each comment against the article headline and first 150 words
on a 0–5 scale. A score of 3 or higher counts as a good reply. The coverage
counts include candidates before filtering. The weighted pick simulates a first
visit with no previously seen stories. It averages over 15 qualifying comments
for Vectorize and all 20 locally.

The production run queried eight hits and appended two distinct candidates
from a ten-hit query for comparison. Only the first eight could be selected.
The Worker rejects a best similarity below 0.40 and favours candidates within
0.05 of the best on a first visit.

Fourteen comments had no good reply among ten production candidates. Try broader
retrieval first, then compare coverage and selection on the same comments.
Each comment moves coverage by five percentage points. The judge estimates
reply quality from excerpts, and the pilot does not measure reader satisfaction.
