"""Inspect existing generated reader phrases and their influence, offline with NumPy."""
import json
from html import escape
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/remarks"


def compare_grades(rankings, rows):
    grades = {(row["comment"], row["id"]): row for row in rows}
    if any((text, aid) not in grades for text, pools in rankings.items()
           for pool in pools for aid in pool):
        return "<p>Some filtered candidates have no grades. Comparison unavailable.</p>"
    parts = ["<h2>Remarks with a good reply</h2><p>Using the existing blind grades "
             "of at least 3 out of 5. Gains and losses count remarks that switched "
             "between having a good reply and having none.</p><table><tr><th>Judge</th>"
             "<th>Ranks</th><th>Before</th><th>Filtered</th><th>Gained</th><th>Lost</th></tr>"]
    for judge in ("jev", "deepseek"):
        for n in (1, 8):
            before, after = [{text for text, pools in rankings.items()
                              if any(grades[text, aid][judge] >= 3 for aid in pools[i][:n])}
                             for i in (0, 1)]
            parts.append(f"<tr><td>{judge}</td><td>Top {n}</td><td>{len(before)}</td>"
                         f"<td>{len(after)}</td><td>{len(after-before)}</td>"
                         f"<td>{len(before-after)}</td></tr>")
    return "".join(parts) + "</table>"


def main():
    phrases = {str(r["id"]): r["comments"] for r in
               map(json.loads, (DATA / "reader_comments/comments.jsonl").read_text().splitlines())}
    ids = np.load(DATA / "benchmark/summaries/original.npz")["ids"].tolist()
    queries = np.load(OUT / "queries.npz")["vectors"]
    vectors = np.load(DATA / "benchmark/replies/reader_comments.npz")["vectors"].reshape(len(ids), 5, -1)
    matches = json.loads((OUT / "matches.json").read_text())["best"]
    index = {k: i for i, k in enumerate(ids)}
    slots = ["Everyday remark", "Feeling", "Joke", "Curious question", "Topic interest"]
    counts = [sum("?" in row[i] for row in phrases.values()) for i in range(5)]
    affected = sum(any("?" in t for t in row) for row in phrases.values())
    questions = np.array([["?" in text for text in phrases[k]] for k in ids])
    scores = np.einsum("qd,apd->qap", queries, vectors)
    filtered = np.where(questions, -np.inf, scores).max(axis=2)
    changed_first = replaced = 0
    rankings = {}
    examples = []
    for original, clean, (text, hits) in zip(scores, filtered, matches.items(), strict=True):
        before = [index[k] for _, k in hits]
        if before != np.argsort(-original.max(axis=1), kind="stable")[:50].tolist():
            raise ValueError("Saved rankings do not match the generated phrases")
        after = np.argsort(-clean, kind="stable")[:8].tolist()
        rankings[text] = ([ids[i] for i in before[:8]], [ids[i] for i in after])
        changed_first += before[0] != after[0]
        replaced += len(set(before[:8]) - set(after))
        sims = original[before]
        if not np.allclose(sims.max(1), [score for score, _ in hits], atol=1e-5):
            raise ValueError("Saved vectors do not reproduce the selected article scores")
        for rank, ((_, aid), slot) in enumerate(zip(hits, sims.argmax(1), strict=True), 1):
            example = phrases[aid][slot]
            if "?" in example:
                examples.append((rank, text, example, slots[slot], aid))
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Reply | Generated phrase audit</title><style>
body{max-width:900px;margin:3em auto;padding:0 4%;font:18px/1.5 Georgia;background:#faf8ef;color:#212820}
h1{border-block:4px double}table{width:100%;border-collapse:collapse}td,th{padding:.6em;border-bottom:1px solid #ccc;text-align:left}
small,table{font:15px/1.5 system-ui}small{color:#715642}article{padding:1em 0;border-top:1px solid #aaa}
a{color:#145953}</style><body><h1>The Reply · Generated phrases</h1>""",
        f"""<p>{sum(counts):,} of {len(ids)*5:,} generated phrases contain a question mark.
At least one appears for {affected:,} of {len(ids):,} articles. Punctuation is a screen,
not a classification of requests. Rhetorical remarks can contain a question mark, and
indirect requests can omit one.</p><table><tr><th>Requested style</th><th>With a question mark</th></tr>"""]
    for label, count in zip(slots, counts):
        parts.append(f"<tr><td>{label}</td><td>{count:,} / {len(ids):,}</td></tr>")
    parts.append("""</table><h2>Best of five comments</h2><p>For each returned article,
this index takes the highest similarity across its five generated phrases.
These counts measure how often a question-mark phrase supplied that score.
They cannot tell us whether the same article would have appeared without it.</p>""")
    for k in (1, 8, 50):
        n = sum(rank <= k for rank, *_ in examples)
        parts.append(f"<p>Top {k} · {n} of {len(matches)*k} ({n/(len(matches)*k):.1%})</p>")
    comparison = (f"Removing phrases containing a question mark changed the first article "
                  f"for {changed_first} of {len(matches)} remarks and replaced {replaced} of "
                  f"{8*len(matches)} articles in the top eight, ignoring reordering.")
    print(comparison)
    parts.append(f"<p>{comparison}</p>")
    results = OUT / "results.json"
    if results.exists():
        parts.append(compare_grades(rankings, json.loads(results.read_text())))
    parts.append("<h2>Examples from the first eight</h2>")
    for rank, text, example, slot, aid in sorted(examples):
        if rank > 8:
            break
        article = json.loads((DATA / f"export/articles/{int(aid)}.json").read_text())
        parts.append(f"""<article><small>Rank {rank} · {escape(slot)} · {escape(article['title'])}</small>
<p>Test remark · {escape(text)}</p>Generated phrase · {escape(example)}</article>""")
    (OUT / "generated-audit.html").write_text("\n".join(parts) + "</body></html>")


if __name__ == "__main__":
    main()
