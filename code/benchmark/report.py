"""Standalone report for the synthetic first-visit benchmark."""
from html import escape
from statistics import mean


def summarize(group):
    good = next((i for i, r in enumerate(group, 1) if r["score"] >= 3), None)
    expected = sum(r["score"] * r["probability"] for r in group)
    return dict(first=group[0]["score"], best=max(r["score"] for r in group),
                expected=expected if any(r["probability"] for r in group) else None,
                good=good)


def render(rows, production=False):
    source = "Production Vectorize" if production else "Local cosine"
    note = ("Live index, simulated first visit using Worker defaults. Two extra candidates "
            "from a ten-result query are diagnostic only." if production else
            "Local cosine search approximates production. Vectorize scores can differ around the cutoff.")
    groups = {}
    for r in rows:
        groups.setdefault(r["comment"], []).append(r)
    stats = [summarize(g) for g in groups.values()]
    n = len(stats)
    selected = [s["expected"] for s in stats if s["expected"] is not None]
    hits = {k: sum(0 < (s["good"] or 11) <= k for s in stats) for k in (1, 8, 10)}
    misses = n - hits[10]
    opportunities = sum(s["good"] is not None and (s["expected"] or 0) < 3 for s in stats)
    if misses > opportunities:
        recommendation = "Test broader retrieval first."
    elif opportunities > misses:
        recommendation = "Test selection and candidate pool changes first."
    else:
        recommendation = "Neither change has a clear lead in this sample."
    cards = [("Closest", f"{mean(s['first'] for s in stats):.2f}"),
             ("Weighted pick", f"{mean(selected):.2f}" if selected else "—"),
             ("Best of ten", f"{mean(s['best'] for s in stats):.2f}")]
    cards.extend((f"Good reply in top {k}", f"{hits[k]/n:.0%}") for k in hits)
    html = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Reply | Matching pilot</title><style>
body{margin:3em auto;padding:0 5%;max-width:960px;background:#faf8ef;color:#232620;font:18px/1.5 Georgia,serif}
h1{font-size:3em;letter-spacing:-.05em;margin:0;border-block:4px double}
section{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:#c4c2b7}
section div{padding:1em;background:#faf8ef}b{display:block;font: bold 2em Georgia;color:#894126}
small,td,th,section{font:14px/1.5 system-ui}summary{cursor:pointer;padding:1em 0}
details{border-top:1px solid #aba99d}small{display:block;color:#64584d}
table{width:100%;text-align:right;border-collapse:collapse}td,th{padding:.45em;border-bottom:1px solid #ddd}
td:nth-child(2),th:nth-child(2){text-align:left}a{color:#164f51}
@media(max-width:600px){section{font-size:12px}section div{padding:.5em}td,th{font-size:12px;padding:.2em}}
</style><body><h1>The Reply</h1>""",
            f"<p>Matching pilot · {source} · {n} synthetic comments · {len(rows)} Jev judgments</p><section>"]
    html.extend(f"<div>{label}<b>{value}</b></div>" for label, value in cards)
    html.append(f"""</section><h2>{recommendation}</h2>
<p>{misses} comments had no good reply in ten results. For {opportunities}, a good reply
was available but the expected pick scored below 3 or no pick qualified.
{hits[10]-hits[8]} first found a good reply at position 9 or 10.</p>
<small>Scores out of 5. Good means ≥3. A 1 indicates topic overlap alone.
Weighted pick averages the first-visit expectation across {len(selected)} qualifying comments.
{note} Jev sees only the headline and opening. These estimates do not measure reader satisfaction.</small>
<h2>Reader comments</h2>""")
    for (comment, group), s in zip(groups.items(), stats):
        pick = "no match" if s["expected"] is None else f"{s['expected']:.2f}"
        html.append(f"""<details><summary>{escape(comment)}
<small>{escape(group[0]['category'])} · Expected {pick} · Best {s['best']:.2f}</small></summary>
<table><tr><th>#</th><th>Article</th><th>Similarity</th><th>Pick</th><th>Reply</th></tr>""")
        for i, r in enumerate(group, 1):
            title = escape(r["title"])
            if r["url"].startswith(("https://", "http://")):
                title = f'<a href="{escape(r["url"])}">{title}</a>'
            html.append(f"""<tr><td>{i}</td><td>{title}</td><td>{r['similarity']:.3f}</td>
<td>{r['probability']:.1%}</td><td>{r['score']:.2f}</td></tr>""")
        html.append("</table></details>")
    return "\n".join(html) + "</body></html>"
