"""Offline paired comparisons. Never submits or changes a judgment."""
import gzip
import hashlib
import json
from collections import Counter
from html import escape
from statistics import mean

from . import grading as e

GOOD = 3
LABELS = {"original": "Headline + opening", "replies": "Average of five comments",
          "blend": "70% comments + 30% article", "best": "Best of five comments"}


def decision(r):
    return {(False, False): "Neither", (True, True): "Both", (False, True): "DeepSeek only",
            (True, False): "Jev only"}[r["jev"] >= 3, r["deepseek"] >= 3]


def metrics(rows):
    counts = Counter()
    for r in rows:
        counts[decision(r)] += 1
    total = sum(counts.values())
    return dict(counts=dict(counts), agreement=(counts["Both"] + counts["Neither"])/total,
                jev=(counts["Both"] + counts["Jev only"])/total,
                deepseek=(counts["Both"] + counts["DeepSeek only"])/total,
                overlap=counts["Both"] / (total-counts["Neither"]) if total > counts["Neither"] else None)


def unique_pairs(data):
    unique = {}
    for groups in data.values():
        for text, rows in groups.items():
            for r in rows:
                pair = text, r["id"]
                if unique.setdefault(pair, r)["score"] != r["score"]:
                    raise ValueError("Inconsistent Jev scores")
    return unique


def ranking_metrics(groups):
    groups = list(groups)
    return dict(good8=mean(any(r["score"] >= GOOD for r in g[:8]) for g in groups),
                good50=mean(any(r["score"] >= GOOD for r in g) for g in groups),
                first=mean(g[0]["score"] for g in groups),
                expected=mean(sum(r["probability"] * r["score"] for r in g[:8]) for g in groups),
                good_pick=mean(sum(r["probability"] for r in g[:8] if r["score"] >= GOOD) for g in groups),
                missed=mean(not any(r["probability"] for r in g) for g in groups))


def measure(data, rows):
    lookup = {(r["comment"], r["id"]): r for r in rows}
    unique = unique_pairs(data)
    if len(lookup) != len(rows) or lookup.keys() != unique.keys():
        raise ValueError("Missing, duplicate or extra judgment")
    if any(r["score"] != lookup[k]["jev"] for k, r in unique.items()):
        raise ValueError("Jev score changed")
    report = {"agreement": metrics(rows), "comments": len({r["comment"] for r in rows})}
    for judge in ("jev", "deepseek"):
        report[judge] = {}
        for name, groups in data.items():
            rescored = {q: [dict(r, score=lookup[q, r["id"]][judge]) for r in hits]
                        for q, hits in groups.items()}
            results = ranking_metrics(rescored.values())
            results["good1"] = mean(group[0]["score"] >= 3 for group in rescored.values())
            report[judge][name] = results
    return report


def compare(rows, data, categories):
    result = measure(data, rows)
    for name, g in data.items():
        if set(g) != set(sum(categories.values(), [])):
            raise ValueError("Unexpected benchmark comments")
        for q, hits in g.items():
            if len(hits) != 50 or len({r["id"] for r in hits}) != 50:
                raise ValueError(f"Invalid pool for {q}")
            odds = e.weights([(r["similarity"], r["id"]) for r in hits])
            if odds != [r["probability"] for r in hits]:
                raise ValueError(f"Selection probabilities changed for {name} / {q}")
    result["categories"] = {}
    for category, comments in categories.items():
        subset = {k: {q: g[q] for q in comments} for k, g in data.items()}
        result["categories"][category] = measure(subset, [r for r in rows if r["comment"] in comments])
    result["union"] = {}
    for judge in ("jev", "deepseek"):
        result["union"][judge] = len({r["comment"] for r in rows if r[judge] >= 3})
    return result


def table(result):
    out = ["""<div class="wide"><table><tr><th>Index</th><th>Judge</th><th>Good first</th>
<th>Good in 8</th><th>Good in 50</th><th>Expected / 5</th><th>Good pick</th></tr>"""]
    for name, label in LABELS.items():
        for key, judge in [("jev", "Jev"), ("deepseek", "DeepSeek")]:
            m = result[key][name]
            out.append(f"""<tr class="{key}"><td>{label if key=='jev' else ''}</td><td>{judge}</td>
<td>{m['good1']:.1%}</td><td>{m['good8']:.1%}</td><td>{m['good50']:.1%}</td>
<td>{m['expected']:.2f}</td><td>{m['good_pick']:.1%}</td></tr>""")
    return "".join(out) + "</table></div>"


def render(result, rows):
    m = result["agreement"]
    counts = Counter(map(decision, rows))
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Reply | Comments only · Four indexes</title><style>
body{max-width:1020px;margin:3em auto;padding:0 4%;background:#faf8ef;color:#202820;font:18px/1.55 Georgia,serif}
h1{font-size:clamp(2.6em,7vw,4em);letter-spacing:-.055em;border-block:4px double;margin:0}
h2{margin:1.4em 0 .5em}small,table,select,input,button,output,summary{font:15px/1.5 system-ui}
table{width:100%;border-collapse:collapse}td,th{padding:.55em;text-align:right}
td:first-child,th:first-child,td:nth-child(2){text-align:left}small,summary{color:#62594e}
article,summary,.jev{border-top:1px solid #aaa}article,summary{padding:.7em 0}h3,p{margin:.5em 0}
a,.deepseek{color:#145953}.deepseek{background:#e6ede4}nav{display:flex;gap:.5em;flex-wrap:wrap;align-items:center;margin:1em 0}
input,select,button{border:1px solid #aaa;padding:.4em;background:#fffdf7;max-width:100%}
input{flex:1}summary,button{cursor:pointer}.wide{overflow:auto}output{margin-right:auto}
details p{font-size:.95em}strong{color:#884124}</style>
<body><h1>The Reply</h1><h2>Comments only · Four indexes</h2>""",
             f"""<p>{result['comments']} synthetic comments · {len(rows):,} distinct pairs · 50 candidates per index</p>
<p>Jev accepted {m['jev']:.1%} of pairs and DeepSeek accepted {m['deepseek']:.1%}.
Their decisions agreed on {m['agreement']:.1%} overall. Among pairs at least one accepted,
both accepted {m['overlap']:.1%}.</p>
<p><strong>{counts['Both']:,}</strong> both · <strong>{counts['DeepSeek only']:,}</strong> DeepSeek only ·
<strong>{counts['Jev only']:,}</strong> Jev only · <strong>{counts['Neither']:,}</strong> neither</p>""",
             table(result),
             f"""<p>Across the union of all four pools, Jev found a good reply for {result['union']['jev']}
comments and DeepSeek for {result['union']['deepseek']}.</p>
<small>Good means ≥3/5. Coverage counts comments with at least one qualifying result before filtering.
Expected score and good pick apply the original first-visit probabilities to the same articles.
Local BGE retrieval can differ from Vectorize. Both judges saw the same comment, headline and opening.
Both judges used the same criteria independently. These are model assessments, not reader votes.</small>
<h2>By category</h2>"""]
    parts.insert(2, """<aside><p>Every test input is a spontaneous remark.
There are no direct questions, topic searches or requests for stories.
Both judges look for a fitting response to a specific opinion, feeling or joke.
The original index uses article text. The three other indexes still use the earlier
five generated phrases per article, including a question slot. Only the test inputs
are comments-only. See the <a href="generated-audit.html">generated phrase audit</a>.</p></aside>""")
    for category, sub in result["categories"].items():
        parts.append(f"<details><summary>{escape(category)} · {sub['comments']} comments</summary>{table(sub)}</details>")
    parts.append("""<h2>Inspect the pairs</h2><nav>
<select id="choice" aria-label="Verdict"><option>Disagreements</option><option>DeepSeek only</option>
<option>Jev only</option><option>Both</option><option>Neither</option><option>All</option></select>
<select id="category" aria-label="Category"><option>All categories</option>""")
    parts.extend(f"<option>{escape(c)}</option>" for c in result["categories"])
    compact = [[decision(r), r["category"], r["comment"], r["title"], r["url"], r["jev"],
                r["deepseek"], r["reason"], r["excerpt"]]
               for r in sorted(rows, key=lambda r: -abs(r["jev"] - r["deepseek"]))]
    parts.append("""</select><input type="search" aria-label="Search pairs" placeholder="Search comments and headlines"></nav>
<nav><output></output><button id="prev">Previous</button><button id="next">Next</button></nav><main></main>
<script>const pairs=""" + json.dumps(compact, ensure_ascii=False).replace("<", "\\u003c") + ";")
    parts.append("""const get=s=>document.querySelector(s), choice=get('#choice'), category=get('#category'), input=get('input');
let hits=[], start=0;
function add(el,tag,text=''){
 const child=document.createElement(tag);child.textContent=text;el.append(child);return child;
}
function show(){
 const main=get('main');main.replaceChildren();
 get('#prev').disabled=!start;get('#next').disabled=start+20>=hits.length;
 get('output').textContent=hits.length?(start+1)+'–'+Math.min(start+20,hits.length)+' of '+hits.length:'No matches';
 for(const [decision,cat,q,title,url,jev,deep,reason,excerpt] of hits.slice(start,start+20)){
  const item=add(main,'article');
  add(item,'small',cat+' · '+decision+' · Jev '+jev.toFixed(2)+' / DeepSeek '+deep);
  add(item,'h3',q);const a=add(item,'a',title);
  if(/^https?:[/][/]/i.test(url)){a.href=url;a.target='_blank';a.rel='noopener noreferrer'}
  add(item,'p','DeepSeek · '+reason);
  const details=add(item,'details');add(details,'summary','Read the shared excerpt');add(details,'p',excerpt);
 }
}
function filter(){
 const term=input.value.trim().toLowerCase();
 hits=pairs.filter(([d,c,q,t])=>(choice.value==='All'||d===choice.value||(choice.value==='Disagreements'&&d.endsWith('only')))
 &&(!category.selectedIndex||category.value===c)&&(q+' '+t).toLowerCase().includes(term));
 start=0;show();
}
choice.onchange=category.onchange=input.oninput=filter;
get('#prev').onclick=()=>{start-=20;show()};get('#next').onclick=()=>{start+=20;show()};filter();
</script></body></html>""")
    return "\n".join(parts)


def backup_judgments(raw, prefix="judgments"):
    backup = e.common.ROOT / "data/backups" / f"{prefix}-{hashlib.sha256(raw).hexdigest()[:16]}.json.gz"
    backup.parent.mkdir(exist_ok=True)
    backup.write_bytes(gzip.compress(raw, mtime=0))
    if gzip.decompress(backup.read_bytes()) != raw:
        raise ValueError("Backup verification failed")
    print(backup)
