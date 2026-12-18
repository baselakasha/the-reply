"""Self-contained, browsable comparison of held-out article picks."""
from html import escape


def render(records, metrics):
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Reply | Picking a reply</title><style>
body{margin:3em auto;padding:0 4%;max-width:1000px;font:18px/1.45 Georgia;background:#faf8ef;color:#242822}
h1{font-size:3em;letter-spacing:-.05em;border-block:4px double;margin:0}
summary{cursor:pointer}table{width:100%;border-collapse:collapse}td,th{text-align:right;padding:.55em;border-bottom:1px solid #ccc}
td:first-child,th:first-child{text-align:left}small,table,select,input,output{font:15px/1.5 system-ui}
nav{display:flex;gap:.6em;flex-wrap:wrap;margin:1em 0}input,select{padding:.45em;max-width:100%}
article{border-top:2px solid;padding:1em 0}section{display:grid;grid-template-columns:1fr 1fr;gap:1.2em}
h3,h4,p{margin:.55em 0}a,.gain{color:#12614e}.loss{color:#963b20}.wide{overflow:auto}
@media(max-width:650px){section{display:block}}
</style><body><h1>The Reply</h1><h2>Which article would the reader see?</h2>
<p>Five held-out folds · 120 synthetic remarks · 50 candidates per remark from the local blended index.
A good reply scores at least 3/5 with both judges. The last column asks whether any such reply
was available in the first eight. Weighted rows show exact first-visit expectations.</p>
<div class="wide"><table><tr><th>Selection</th><th>Both</th><th>Jev</th><th>DeepSeek</th>
<th>Jev / 5</th><th>DeepSeek / 5</th><th>In eight</th></tr>"""]
    for name, label in [("weighted", "Current weighting"), ("first", "Highest similarity"),
                        ("learned", "Reranker"), ("three", "Weighted top three")]:
        m = metrics[name]
        parts.append(f"""<tr><td>{label}</td><td>{m['both']:.1%}</td><td>{m['jev']:.1%}</td>
<td>{m['deepseek']:.1%}</td><td>{m['jev_mean']:.2f}</td><td>{m['deepseek_mean']:.2f}</td>
<td>{m['coverage8']:.1%}</td></tr>""")
    parts.append("</table></div>")
    for key, label in (("vs_first", "highest similarity"), ("vs_weighted", "current weighting")):
        d = metrics[key]
        lo, hi = d["ci"]
        parts.append(f"<p>Reranker vs {label} · {100*d['delta']:+.1f} percentage points "
                     f"(95% paired bootstrap interval {100*lo:+.1f} to {100*hi:+.1f}).</p>")
    parts.append("""<small>Intervals resample comments with fixed held-out predictions. The same judges
provided training and evaluation labels. These estimates measure agreement with them.
The live index may return different articles.</small>
<h2>Changes from highest similarity</h2><div class="wide"><table><tr><th>Category</th>
<th>Before</th><th>After</th><th>Gained</th><th>Lost</th></tr>""")
    for c, m in metrics["categories"].items():
        d = m["vs_first"]
        parts.append(f"""<tr><td>{escape(c)}</td><td>{m['first']['both']:.1%}</td>
<td>{m['learned']['both']:.1%}</td><td>{d['gains']}</td><td>{d['losses']}</td></tr>""")
    parts.append("""</table></div><h2>Read the replies</h2><nav>
<input type="search" aria-label="Search" placeholder="Find a remark or headline">
<select aria-label="Outcome"><option value="">All outcomes</option><option>Gain</option>
<option>Loss</option><option>Changed, same verdict</option><option>Same article</option></select>
<output></output></nav>""")
    for r in records:
        p, m = r["probabilities"], r["metrics"]
        change = m["learned"]["both"] - m["first"]["both"]
        tag = ("Gain" if change > 0 else "Loss" if change < 0 else
               "Same article" if p["first"] == p["learned"] else "Changed, same verdict")
        parts.append(f"""<article data-tag="{tag}"><small>{escape(r['category'])} · Fold {r['fold']+1}
· <b class="{tag.lower().split()[0]}">{tag}</b></small><h3>{escape(r['comment'])}</h3><section>""")
        for name, label in (("first", "Highest similarity"), ("learned", "Reranker")):
            parts.append(f"<div><small>{label}</small>")
            if p[name]:
                item = r["candidates"][next(iter(p[name]))]
                url = item["url"] or ""
                title = escape(item["title"])
                if url.startswith(("https://", "http://")):
                    title = f'<a href="{escape(url)}">{title}</a>'
                parts.append(f"""<h4>{title}</h4><small>Jev {item['jev']:.2f} · DeepSeek {item['deepseek']:.2f}</small>
<p>DeepSeek · {escape(item['reason'])}</p><details><summary>Article opening</summary>
<p>{escape(item['excerpt'])}</p></details>""")
            else:
                parts.append("<p>No match</p>")
            parts.append("</div>")
        parts.append("</section></article>")
    parts.append("""<script>
const input=document.querySelector('input'), select=document.querySelector('select');
function filter(){
 let count=0;
 for(const row of document.querySelectorAll('article')){
  const text=[...row.querySelectorAll('h3,h4')].map(x=>x.textContent).join(' ').toLowerCase();
  row.hidden=(select.value && row.dataset.tag!==select.value)||!text.includes(input.value.trim().toLowerCase());
  if(!row.hidden) count++;
 }
 document.querySelector('output').textContent=count+(count===1?' remark':' remarks');
}
input.oninput=select.onchange=filter;filter();
</script></body></html>""")
    return "\n".join(parts)
