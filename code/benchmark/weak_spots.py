"""Where does even the judge find nothing good? Pass rate by remark category, the failures, and what the passes are made of.

    uv run python -m benchmark.weak_spots

Reads the 'judge top 20' picks from benchmark.depth_test (DeepSeek grades cached by benchmark.headline_eval --run).
"""
import json
from collections import Counter

from . import grading
from .remarks import COMMENTS, RUBRIC, SYSTEM


def main():
    picks = json.loads((grading.OUT / "pool/depth_matches.json").read_text())["judge top 20"]
    rows = []
    for row, _, st in grading.article_jobs(picks, 1, COMMENTS, RUBRIC):
        p = grading.cache_path("second_opinion/cache", grading.request(st, SYSTEM))
        art = json.loads(next(f for f in (grading.EXPORT / "articles" / f"{row['id']}.json", grading.OUT / "pool/articles" / f"{row['id']}.json") if f.exists()).read_text())
        rows.append(dict(row, ds=json.loads(p.read_text())["deepseek"], source=art["source"], cats=art.get("categories", [])[:1]))
    print(f"{'category':18} {'pass':>5}")
    for cat in COMMENTS:
        r = [x for x in rows if x["category"] == cat]
        print(f"{cat:18} {sum(x['ds'] >= 3 for x in r) / len(r):5.0%}  ({sum(x['ds'] >= 3 for x in r)}/{len(r)})")
    print("\nsource of the first article:  passes vs fails")
    for name, flag in (("pass", True), ("fail", False)):
        print(" ", name, dict(Counter(x["source"] for x in rows if (x["ds"] >= 3) == flag)))
    print("\ntop sections of passes:", Counter(c for x in rows if x["ds"] >= 3 for c in x["cats"]).most_common(8))
    print("\nfailures:")
    for x in rows:
        if x["ds"] < 3:
            print(f"  [{x['category']}] {x['comment'][:70]}\n      -> {x['title'][:80]} ({x['source']}, {x['ds']})")


if __name__ == "__main__":
    main()
