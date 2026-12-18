"""Build a self-contained, searchable local view of the exported summaries."""
import json
import re
from pathlib import Path

PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Reply | Summary archive</title>
<style>
*{box-sizing:border-box}
body{background:#faf8ef;color:#23271f;font:18px/1.54 Georgia,serif;margin:2rem auto;padding:0 5%;max-width:980px}
header{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;border-block:4px double}
h1{font-size:clamp(2.4rem,7vw,4rem);letter-spacing:-.055em;margin:0}
header span{font-style:italic}
small,button,input,select,output{font:15px system-ui}
nav,footer{display:flex;gap:.6em;align-items:center;flex-wrap:wrap;margin:1em 0}
input,select,button{background:#fffdf6;border:1px solid #77796a;padding:.65em;border-radius:.25em}
input{flex:1;min-width:180px}button{color:#174e45;cursor:pointer}button:disabled{opacity:.45;cursor:default}
output{margin-right:auto}article{border-top:1px solid #bcb8a9;padding:1em 0}
small{color:#716046}a{color:#164e45;text-decoration:none}a:hover{text-decoration:underline}
h2{font-size:1.3em;line-height:1.25;margin:.3em 0}p{margin:.25em 0}
</style>
<header><h1>The Reply</h1><span>Summary archive</span></header>
<p>Internal search experiment · DeepSeek V4.1 Flash</p>
<small>Generated summaries can contain errors. Open a headline to check the original article.</small>
<nav><input type="search" aria-label="Search" placeholder="Search headlines, summaries or IDs">
<select aria-label="Source"><option value="">Both sources</option><option value="wikinews">Wikinews</option>
<option value="globalvoices">Global Voices</option></select>
<select aria-label="Review filter" id="review"><option value="">All summaries</option>
<option value="meta">Possible non-answer</option><option value="length">Outside 15–35 words</option></select></nav>
<footer><output aria-live="polite"></output><button id="back">Previous</button><button id="next">Next</button></footer>
<main></main>
<script>
const rows = ARCHIVE_DATA;
const input=document.querySelector('input'), source=document.querySelector('select');
const review=document.querySelector('#review');
const back=document.querySelector('#back'), next=document.querySelector('#next'), main=document.querySelector('main');
let offset=0, hits=rows;
const size=20;
function draw(){
  main.replaceChildren();
  back.disabled=offset===0;
  next.disabled=offset+size>=hits.length;
  document.querySelector('output').textContent=hits.length ?
    (offset+1)+'–'+Math.min(offset+size,hits.length)+' of '+hits.length.toLocaleString() : 'No matches';
  for(const [id,site,title,summary,url,flags] of hits.slice(offset,offset+size)){
    const item=document.createElement('article'), meta=document.createElement('small');
    const head=document.createElement('h2'), link=document.createElement('a'), body=document.createElement('p');
    meta.textContent=(site==='wikinews'?'Wikinews':'Global Voices')+' · #'+id+(flags.includes('meta')?' · Check wording':'')+(flags.includes('length')?' · Check length':'');
    link.textContent=title;
    if(/^https?:[/][/]/i.test(url)){link.href=url;link.target='_blank';link.rel='noopener noreferrer'}
    head.append(link);body.textContent=summary;item.append(meta,head,body);main.append(item);
  }
}
function filter(){
  const term=input.value.trim().toLowerCase();
  hits=rows.filter(([id,site,title,summary,url,flags])=>(!review.value||flags.includes(review.value))&&(!source.value||source.value===site)&&
    (String(id)===term||(title+' '+summary).toLowerCase().includes(term)));
  offset=0;draw();
}
input.oninput=source.onchange=review.onchange=filter;
back.onclick=()=>{offset-=size;draw()};
next.onclick=()=>{offset+=size;draw()};
draw();
</script></html>"""


def review_flags(text):
    flags = []
    if not 15 <= len(text.split()) <= 35:
        flags.append("length")
    if re.search(r"^(?:the (?:article|text|source) |sorry|i can.t|i cannot|as an ai|here.s|summary:)"
                 r"|not (?:mention|specify|report)|insufficient information", text, re.I):
        flags.append("meta")
    return flags


def render(rows):
    data = [[r[k] for k in ("id", "source", "title", "summary", "url")] + [review_flags(r["summary"])] for r in rows]
    return PAGE.replace("ARCHIVE_DATA", json.dumps(data).replace("<", "\\u003c"))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2] / "data/summaries"
    with (root / "deepseek.jsonl").open() as lines:
        (root / "index.html").write_text(render(map(json.loads, lines)))
