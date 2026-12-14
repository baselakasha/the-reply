"""Compute the 'famous or fun' rank from stored scores and show the best and worst.

    uv run python -m ranking.rank [--top 25] [--source wikinews|globalvoices] [--category Wackynews]

Weights live in ranking/questions.py. Nothing here calls the API.
"""
import argparse
import statistics
from collections import defaultdict

from ingest import common
from ranking import questions as q

SQL = """
SELECT a.id, a.source, a.title, a.categories, a.published_at::date, s.question, s.value
FROM article_scores s JOIN news_articles a ON a.id = s.article_id
WHERE s.model = %s AND (%s::text IS NULL OR a.source = %s) AND (%s::text IS NULL OR a.categories @> ARRAY[%s])
"""


def load(source=None, category=None) -> list[dict]:
    meta, ans = {}, defaultdict(dict)
    with common.connect() as conn, conn.cursor() as cur:
        cur.execute(SQL, (q.MODEL, source, source, category, category))
        for aid, src, title, cats, day, question, value in cur.fetchall():
            meta[aid] = {"id": aid, "source": src, "title": title, "categories": cats, "date": day}
            ans[aid][question] = value
    out = []
    required = set(q.NOULS) | {"engaging"}
    for aid, a in ans.items():
        if required <= a.keys():
            out.append({**meta[aid], "answers": a, "scores": q.composite(a)})
    return sorted(out, key=lambda r: -r["scores"]["rank"])


def show(rows, label):
    print(f"\n{label}")
    for r in rows:
        s, a = r["scores"], r["answers"]
        grim = f"grim {a['grim']:.2f}" if "grim" in a else "grim  -- "
        print(f"  {s['rank']:+.2f}  eng {a['engaging']:.1f}  funny {a['funny']:.2f}  surp {a['surprising']:.2f}  "
              f"known {s['known']:.2f}  {grim}  [{r['source'][:2]} {r['date'] or '----'}] {r['title'][:62]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--source")
    ap.add_argument("--category")
    ap.add_argument("--light", action="store_true",
                    help="light mode: only articles whose P(grim) is below the 'no' threshold")
    args = ap.parse_args()
    rows = load(args.source, args.category)
    if args.light:
        rows = [r for r in rows if r["answers"].get("grim", 1.0) < q.NO]
    if not rows:
        raise SystemExit("No scored articles match.")
    ranks = [r["scores"]["rank"] for r in rows]
    qs = statistics.quantiles(ranks, n=10)
    print(f"{len(rows)} scored articles. Rank deciles: min {min(ranks):+.2f}, p10 {qs[0]:+.2f}, "
          f"median {statistics.median(ranks):+.2f}, p90 {qs[-1]:+.2f}, max {max(ranks):+.2f}")
    show(rows[:args.top], f"TOP {args.top}")
    show(rows[-8:], "BOTTOM 8")


if __name__ == "__main__":
    main()
