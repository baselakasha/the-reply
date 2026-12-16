"""A usage report from the Workers Analytics Engine dataset `the_reply`: an HTML page, opened in your browser.

    uv run --no-project code/scripts/stats.py            # the last 7 days: writes data/stats/report.html and opens it
    uv run --no-project code/scripts/stats.py --days 30
    uv run --no-project code/scripts/stats.py --no-open  # write the page, do not open it
    uv run --no-project code/scripts/stats.py --text     # print the summary in the terminal instead
    uv run --no-project code/scripts/stats.py --raw      # print the latest data points as they were written

Reads CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN from the root .env (the token needs Account Analytics Read).
It only reads, and never prints the token. What the Worker records is described in docs/analytics.md: fixed words,
scores and article ids, never anything a reader wrote. Story titles come from data/export/articles if that folder
exists (it does after `embed.export_articles`), because the dataset holds ids only. The page is one file with no
scripts or fonts loaded from the internet, so opening it sends nothing anywhere.
"""
import argparse
import datetime as dt
import html
import json
import sys
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = "the_reply"
DEFAULT_OUT = ROOT / "data" / "stats" / "report.html"
WEAK_SCORE = 0.45  # a match scoring under this is "weak" (the Worker's own cut-off for no match is 0.40)


def read_env() -> dict[str, str]:
    values = {}
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def run(sql: str, account: str, token: str) -> list[dict]:
    request = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/analytics_engine/sql",
        data=(sql + " FORMAT JSON").encode(),
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)["data"]
    except urllib.error.HTTPError as error:
        message = error.read().decode(errors="replace")[:300]
        if "unable to find type of column" in message:
            return []  # the dataset has no data yet
        sys.exit(f"Analytics Engine said HTTP {error.code}: {message}")


def title_of(article_id: str) -> str:
    path = ROOT / "data" / "export" / "articles" / f"{article_id}.json"
    try:
        return json.loads(path.read_text())["title"][:80]
    except (OSError, KeyError, ValueError):
        return ""


def number(value) -> float:
    return float(value) if value is not None else 0.0


def collect(days: int, account: str, token: str) -> dict:
    """Everything the report shows, as plain data."""
    since = f"timestamp > NOW() - INTERVAL '{days}' DAY"

    def q(sql: str) -> list[dict]:
        return run(sql, account, token)

    outcomes = {r["outcome"]: int(number(r["n"])) for r in q(
        f"SELECT blob2 AS outcome, SUM(_sample_interval) AS n FROM {DATASET} WHERE blob1 = 'match' AND {since} GROUP BY outcome")}
    matched, no_match, rejected = (outcomes.get(k, 0) for k in ("matched", "no_match", "bad_request"))

    quality = q(f"SELECT SUM(_sample_interval * double1) / SUM(_sample_interval) AS best, "
                f"SUM(_sample_interval * double2) / SUM(_sample_interval) AS cands FROM {DATASET} "
                f"WHERE blob1 = 'match' AND blob2 = 'matched' AND {since}")
    weak = q(f"SELECT SUM(_sample_interval) AS n FROM {DATASET} WHERE blob1 = 'match' AND blob2 = 'matched' "
             f"AND double1 < {WEAK_SCORE} AND {since}")

    per_day: dict[str, dict[str, int]] = {}
    for r in q(f"SELECT toDate(timestamp) AS day, blob2 AS outcome, SUM(_sample_interval) AS n FROM {DATASET} "
               f"WHERE blob1 = 'match' AND {since} GROUP BY day, outcome"):
        per_day.setdefault(str(r["day"])[:10], {})[r["outcome"]] = int(number(r["n"]))
    today = dt.datetime.now(dt.timezone.utc).date()
    day_rows = []
    for back in range(days - 1, -1, -1):  # every day in the range, oldest first, including quiet ones
        day = (today - dt.timedelta(days=back)).isoformat()
        d = per_day.get(day, {})
        day_rows.append({"day": day, "matched": d.get("matched", 0), "no_match": d.get("no_match", 0),
                         "rejected": d.get("bad_request", 0)})

    via = [{"via": r["detail"] or "(unknown)", "views": int(number(r["n"]))} for r in q(
        f"SELECT blob3 AS detail, SUM(_sample_interval) AS n FROM {DATASET} WHERE blob1 = 'article' AND blob2 = 'ok' "
        f"AND {since} GROUP BY detail ORDER BY n DESC")]
    top = [{"id": r["article"], "views": int(number(r["n"])), "title": title_of(r["article"])} for r in q(
        f"SELECT blob4 AS article, SUM(_sample_interval) AS n FROM {DATASET} WHERE blob1 = 'article' AND blob2 = 'ok' "
        f"AND {since} GROUP BY article ORDER BY n DESC LIMIT 10")]
    problems = [{"event": r["event"], "outcome": r["outcome"], "detail": r["detail"], "count": int(number(r["n"]))} for r in q(
        f"SELECT blob1 AS event, blob2 AS outcome, blob3 AS detail, SUM(_sample_interval) AS n FROM {DATASET} "
        f"WHERE (blob1 = 'error' OR blob2 = 'not_found') AND {since} GROUP BY event, outcome, detail ORDER BY n DESC")]

    sent = matched + no_match
    return {
        "days": days, "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "sent": sent, "matched": matched, "no_match": no_match, "rejected": rejected,
        "rate": (matched / sent) if sent else None,
        "avg_best": number(quality[0]["best"]) if quality and quality[0]["best"] is not None else None,
        "avg_cands": number(quality[0]["cands"]) if quality and quality[0]["cands"] is not None else None,
        "weak": int(number(weak[0]["n"])) if weak and weak[0]["n"] is not None else 0,
        "per_day": day_rows, "via": via, "top": top, "problems": problems,
        "served": sum(v["views"] for v in via),
    }


def latest(account: str, token: str) -> list[dict]:
    return run(f"SELECT timestamp, blob1 AS event, blob2 AS outcome, blob3 AS detail, blob4 AS article, double1 AS best, "
               f"double2 AS candidates, double3 AS seen FROM {DATASET} ORDER BY timestamp DESC LIMIT 30", account, token)


# ---------------------------------------------------------------------------------------------------- terminal


def text_table(rows: list[list], headers: list[str]) -> None:
    if not rows:
        print("  (nothing yet)")
        return
    cells = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in cells)) for i, h in enumerate(headers)]
    print("  " + "  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    for r in cells:
        print("  " + "  ".join(c.rjust(w) if c.replace(".", "", 1).replace("-", "", 1).isdigit() else c.ljust(w) for c, w in zip(r, widths)))


def print_text(d: dict) -> None:
    print(f"The Reply, last {d['days']} day{'s' if d['days'] != 1 else ''}\n\nComments")
    text_table([[d["sent"], d["matched"], d["no_match"], d["rejected"], f"{100 * d['rate']:.0f}%" if d["rate"] is not None else "-"]],
               ["sent", "matched", "no match", "rejected", "match rate"])
    if d["avg_best"] is not None:
        print(f"\n  average best score of matched comments: {d['avg_best']:.3f} (across {d['avg_cands']:.1f} candidates on average)")
        print(f"  matched but with a weak score (under {WEAK_SCORE}): {d['weak']}")
    print("\nPer day")
    text_table([[r["day"], r["matched"], r["no_match"], r["rejected"]] for r in reversed(d["per_day"]) if r["matched"] or r["no_match"] or r["rejected"]],
               ["day", "matched", "no match", "rejected"])
    print("\nStories served, by how the reader got there")
    text_table([[r["via"], r["views"]] for r in d["via"]], ["via", "views"])
    print("\nMost served stories")
    text_table([[r["id"], r["views"], r["title"]] for r in d["top"]], ["article", "views", "title"])
    print("\nProblems")
    text_table([[r["event"], r["outcome"], r["detail"], r["count"]] for r in d["problems"]], ["event", "outcome", "detail", "count"])


# ---------------------------------------------------------------------------------------------------- html

# Colours: the three-slot categorical palette from the dataviz skill (checked for colour-blind separation in light and
# dark). Counts are always printed (on the bars, in the table), so colour is never the only carrier of meaning.
CSS = """
:root { color-scheme: light dark; --page:#f9f9f9; --surface:#ffffff; --ink:#191919; --ink2:#666666; --grid:#e7e7e7;
  --axis:#c2c2c2; --edge:rgba(11,11,11,.10); --matched:#257de0; --nomatch:#f47230; --rejected:#00b894; --onfill:#ffffff; }
@media (prefers-color-scheme: dark) { :root { --page:#0b0b0b; --surface:#191919; --ink:#efefef; --ink2:#9c9c9c;
  --grid:#303030; --axis:#474747; --edge:rgba(255,255,255,.10); --matched:#338ced; --nomatch:#e76624; --rejected:#00a888; } }
* { box-sizing: border-box; }
body { margin: 0; padding: 2rem 1rem 4rem; background: var(--page); color: var(--ink);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 64rem; margin: 0 auto; }
h1 { font-size: 1.6rem; margin: 0 0 .15rem; } h2 { font-size: 1.05rem; margin: 0 0 .75rem; }
.sub { color: var(--ink2); margin: 0 0 1.5rem; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: .75rem; margin-bottom: 1rem; }
.card { background: var(--surface); border: 1px solid var(--edge); border-radius: 10px; padding: 1rem 1.1rem; margin-bottom: 1rem; }
.tile .num { font-size: 2.2rem; font-weight: 700; line-height: 1.1; font-variant-numeric: tabular-nums; }
.tile .lab { color: var(--ink2); font-size: .85rem; }
.legend { display: flex; flex-wrap: wrap; gap: .4rem 1.2rem; color: var(--ink2); font-size: .85rem; margin-bottom: .75rem; }
.legend i { display: inline-block; width: .8rem; height: .8rem; border-radius: 3px; margin-right: .4rem; vertical-align: -1px; }
.chart { position: relative; height: 15rem; margin-left: 2.2rem; border-bottom: 1px solid var(--axis); }
.grid { position: absolute; left: 0; right: 0; border-top: 1px solid var(--grid); }
.grid span { position: absolute; left: -2.2rem; width: 1.9rem; text-align: right; top: -.6rem; color: var(--ink2); font-size: .75rem; }
.cols { position: absolute; inset: 0; display: flex; align-items: flex-end; gap: 4px; }
.col { flex: 1 1 0; min-width: 0; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; position: relative; outline-offset: 2px; }
.col .total { text-align: center; font-size: .75rem; color: var(--ink2); font-variant-numeric: tabular-nums; margin-bottom: 2px; }
.seg { margin-top: 2px; min-height: 2px; }
.seg.top { border-radius: 4px 4px 0 0; }
.matched { background: var(--matched); } .no_match { background: var(--nomatch); } .rejected { background: var(--rejected); }
.col:hover, .col:focus { background: color-mix(in srgb, var(--ink) 6%, transparent); }
.xaxis { display: flex; gap: 4px; margin-left: 2.2rem; color: var(--ink2); font-size: .72rem; margin-top: .3rem; }
.xaxis span { flex: 1 1 0; min-width: 0; text-align: center; white-space: nowrap; overflow: visible; }
.tip { position: fixed; pointer-events: none; z-index: 5; background: var(--surface); color: var(--ink); border: 1px solid var(--axis);
  border-radius: 8px; padding: .5rem .7rem; font-size: .82rem; box-shadow: 0 4px 14px rgba(0,0,0,.18); display: none; white-space: nowrap; }
.tip b { display: block; margin-bottom: .2rem; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: .35rem .6rem .35rem 0; border-bottom: 1px solid var(--grid); }
th { color: var(--ink2); font-weight: 600; font-size: .8rem; } td.n, th.n { text-align: right; padding-right: 1rem; }
.two { display: grid; grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr)); gap: 1rem; }
.empty { color: var(--ink2); } .note { color: var(--ink2); font-size: .8rem; margin-top: .5rem; }
@media (forced-colors: active) { .seg { border: 1px solid CanvasText; } }
"""

SCRIPT = """
const tip = document.getElementById('tip');
function show(e) {
  const c = e.currentTarget;
  tip.innerHTML = c.dataset.tip;
  tip.style.display = 'block';
  const r = c.getBoundingClientRect();
  const x = Math.min(window.innerWidth - tip.offsetWidth - 8, Math.max(8, r.left + r.width / 2 - tip.offsetWidth / 2));
  tip.style.left = x + 'px'; tip.style.top = Math.max(8, r.top - tip.offsetHeight - 8) + 'px';
}
function hide() { tip.style.display = 'none'; }
document.querySelectorAll('.col').forEach(c => {
  c.addEventListener('mouseenter', show); c.addEventListener('mouseleave', hide);
  c.addEventListener('focus', show); c.addEventListener('blur', hide);
});
"""


def e(value) -> str:
    return html.escape(str(value), quote=True)


def html_table(headers: list[tuple[str, bool]], rows: list[list]) -> str:
    if not rows:
        return '<p class="empty">Nothing yet.</p>'
    head = "".join(f'<th class="n">{e(h)}</th>' if num else f"<th>{e(h)}</th>" for h, num in headers)
    body = "".join("<tr>" + "".join(f'<td class="n">{e(c)}</td>' if headers[i][1] else f"<td>{e(c)}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def chart(per_day: list[dict]) -> str:
    peak = max((r["matched"] + r["no_match"] + r["rejected"] for r in per_day), default=0)
    if peak == 0:
        return '<p class="empty">No comments in this period yet.</p>'
    step = 1 if peak <= 5 else 2 if peak <= 10 else 5 if peak <= 25 else 10 if peak <= 60 else 20 if peak <= 120 else 50
    top = ((peak + step - 1) // step) * step  # a round top of the scale, so the gridlines are whole numbers
    grid = "".join(f'<div class="grid" style="bottom:{100 * v / top:.2f}%"><span>{v}</span></div>' for v in range(step, top + 1, step))
    label_every = max(1, len(per_day) // 8)
    cols, xs = [], []
    for i, r in enumerate(per_day):
        total = r["matched"] + r["no_match"] + r["rejected"]
        parts = [("matched", "Matched", r["matched"]), ("no_match", "No match", r["no_match"]), ("rejected", "Rejected", r["rejected"])]
        tip = f"<b>{e(r['day'])}</b>" + "".join(f"{label}: {n}<br>" for _, label, n in parts) + f"Total: {total}"
        shown = [p for p in parts if p[2] > 0]
        # Matched sits at the bottom, then no match, then rejected. The page lists the topmost first, and that one gets the rounded end.
        segs = "".join(f'<div class="seg {name}{" top" if k == 0 else ""}" style="height:{100 * n / top:.2f}%"></div>'
                       for k, (name, _, n) in enumerate(shown[::-1]))
        total_label = f'<div class="total">{total}</div>' if total else ""
        cols.append(f'<div class="col" tabindex="0" data-tip="{e(tip)}" aria-label="{e(r["day"])}: {total} comments">{total_label}{segs}</div>')
        xs.append(f"<span>{e(r['day'][5:])}</span>" if i % label_every == 0 or i == len(per_day) - 1 else "<span></span>")
    return (f'<div class="chart">{grid}<div class="cols">{"".join(cols)}</div></div><div class="xaxis">{"".join(xs)}</div>')


def render_html(d: dict) -> str:
    rate = f"{100 * d['rate']:.0f}%" if d["rate"] is not None else "-"
    score = f"{d['avg_best']:.2f}" if d["avg_best"] is not None else "-"
    tiles = [(d["sent"], "comments sent"), (rate, "found a story"), (score, "average best score"),
             (d["served"], "stories served"), (sum(p["count"] for p in d["problems"]), "problems")]
    tile_html = "".join(f'<div class="card tile" style="margin:0"><div class="num">{e(n)}</div><div class="lab">{e(label)}</div></div>' for n, label in tiles)
    per_day_rows = [[r["day"], r["matched"], r["no_match"], r["rejected"]] for r in reversed(d["per_day"]) if r["matched"] or r["no_match"] or r["rejected"]]
    legend = ('<div class="legend"><span><i class="matched"></i>Matched</span><span><i class="no_match"></i>No match</span>'
              '<span><i class="rejected"></i>Rejected (empty or invalid)</span></div>')
    weak = (f'<p class="note">{d["weak"]} of the {d["matched"]} matches scored under {WEAK_SCORE} (the cut-off for no match is 0.40). '
            f'Average candidates considered per match: {d["avg_cands"]:.1f}.</p>') if d["avg_best"] is not None else ""
    problems = html_table([("Event", False), ("Outcome", False), ("Detail", False), ("Count", True)],
                          [[p["event"], p["outcome"], p["detail"], p["count"]] for p in d["problems"]]) if d["problems"] else '<p class="empty">No errors and no missing stories.</p>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Reply: usage, last {d['days']} days</title><style>{CSS}</style></head>
<body><main>
<h1>The Reply: usage</h1>
<p class="sub">Last {d['days']} day{'s' if d['days'] != 1 else ''} &middot; generated {e(d['generated'])} &middot; days are UTC &middot; the reader's words are never recorded</p>
<div class="tiles">{tile_html}</div>
<section class="card"><h2>Comments per day</h2>{legend}{chart(d['per_day'])}{weak}</section>
<section class="card"><h2>The same numbers as a table</h2>{html_table([("Day", False), ("Matched", True), ("No match", True), ("Rejected", True)], per_day_rows)}</section>
<div class="two">
<section class="card"><h2>Most served stories</h2>{html_table([("Article", False), ("Title", False), ("Views", True)], [[t["id"], t["title"], t["views"]] for t in d["top"]])}</section>
<section class="card"><h2>How readers reached a story</h2>{html_table([("Via", False), ("Views", True)], [[v["via"], v["views"]] for v in d["via"]])}
<p class="note">match = from a comment; id = a link in the side rail or the browser's Back; random and well-known = the fallback.</p></section>
</div>
<section class="card"><h2>Problems</h2>{problems}</section>
</main><div id="tip" class="tip" role="tooltip"></div><script>{SCRIPT}</script></body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=7, help="how many days back (default 7)")
    ap.add_argument("--text", action="store_true", help="print the summary in the terminal instead of making a page")
    ap.add_argument("--raw", action="store_true", help="print the latest data points as written")
    ap.add_argument("--no-open", action="store_true", help="write the page but do not open the browser")
    ap.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT, help=f"where to write the page (default {DEFAULT_OUT.relative_to(ROOT)})")
    args = ap.parse_args()
    env = read_env()
    account, token = env.get("CLOUDFLARE_ACCOUNT_ID"), env.get("CLOUDFLARE_API_TOKEN")
    if not account or not token:
        sys.exit("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in the root .env.")

    if args.raw:
        rows = latest(account, token)
        text_table([[r["timestamp"], r["event"], r["outcome"], r["detail"], r["article"], r["best"], r["candidates"], r["seen"]] for r in rows],
                   ["time (UTC)", "event", "outcome", "detail", "article", "best", "cands", "seen"])
        return
    data = collect(max(1, args.days), account, token)
    if args.text:
        print_text(data)
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_html(data), encoding="utf-8")
    print(f"wrote {args.out}")
    if not args.no_open:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
