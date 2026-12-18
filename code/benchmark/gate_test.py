"""Could the judge decide 'nothing matched' instead of the cosine cutoff? Short reactions and gibberish against the 120 remarks.

    python -m benchmark.gate_test embed        (torch environment, as benchmark.headline_embed: top 8 of the live index for each text)
    uv run python -m benchmark.gate_test judge [--run]   (project environment: five-question average of each of the 8)

Prints, for each group, the best of the eight judge averages (what a judge gate would compare with a floor).
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/pool"
REACTIONS = ["thats boring", "that's boring", "meh", "lol", "whatever", "interesting", "I disagree", "wow", "this is so sad",
             "Well, that's typical.", "ugh", "nobody cares", "so true", "not again", "I can't even"]
GIBBERISH = ["asdkjh qwe zxcv", "qqqq wwww", "zzzz xxxx cccc", "lorem ipsum dolor sit amet", "hjkl hjkl", "aaaaaaa", "123456 7890",
             "fghfgh dfgdfg", "blorp snarf wibble", "xyzzy plugh"]


def embed():
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    name = "BAAI/bge-small-en-v1.5"
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(name, local_files_only=True)
    model = AutoModel.from_pretrained(name, local_files_only=True, use_safetensors=True).eval().to(device)
    texts = REACTIONS + GIBBERISH
    with torch.inference_mode():
        t = tok(texts, padding=True, truncation=True, max_length=128, return_tensors="pt").to(device)
        q = torch.nn.functional.normalize(model(**t).last_hidden_state[:, 0], dim=1).cpu().numpy()
    with np.load(OUT / "vectors.npz") as f:
        ids, content = f["ids"].tolist(), f["content"]
    live = json.loads((OUT / "pools.json").read_text())["fame_all"]
    pos = {int(i): n for n, i in enumerate(ids)}
    sims = q @ content[np.array([pos[int(i)] for i in live])].T
    top = {c: [[float(sims[n, k]), str(live[k])] for k in np.argsort(-sims[n], kind="stable")[:8]] for n, c in enumerate(texts)}
    (OUT / "gate_top.json").write_text(json.dumps(top))
    print("saved", len(top))


def judge(run):
    from typesafe_sdk import TypeSafeClient

    from ranking import questions as q
    from . import grading
    from .judge_variants import LIVE_QUESTIONS, state

    top = json.loads((OUT / "gate_top.json").read_text())
    remark_top = json.loads((OUT / "headline_matches.json").read_text())["0.0"]
    groups = {"real remarks (120)": remark_top, "short reactions": {c: top[c] for c in REACTIONS}, "gibberish": {c: top[c] for c in GIBBERISH}}
    path = lambda st: grading.cache_path("judge_variants/cache", q.MODEL, {k: v.model_dump() for k, v in LIVE_QUESTIONS.items()}, st)
    jobs = [(g, c, h[1], state(c, h[1], 150)) for g, hits in groups.items() for c, hh in hits.items() for h in hh]
    pending = [st for _, _, _, st in jobs if not path(st).exists()]
    print(len(jobs), "pairs,", len(pending), "to send")
    if pending and not run:
        return
    if pending:
        with TypeSafeClient(api_key=os.environ.get("TYPESAFE_API_KEY") or os.environ["TYPE_SAFE_KEY"]) as client:
            def one(st):
                resp = client.system_one(state=st, questions=LIVE_QUESTIONS, model=q.MODEL)
                grading.save(path(st), {k: resp.model_dump()["answers"][k]["noul"] for k in LIVE_QUESTIONS})
            with ThreadPoolExecutor(12) as ex:
                list(ex.map(one, pending))
    best = {}
    for g, c, i, st in jobs:
        a = json.loads(path(st).read_text())
        best.setdefault((g, c), []).append(sum(a.values()) / len(a))
    for g in groups:
        vals = sorted(max(v) for (gg, _), v in best.items() if gg == g)
        print(f"\n{g}: best judge average per text, sorted: " + " ".join(f"{x:.2f}" for x in vals))
    print("\nshort reactions and gibberish, best average and the cosine of the first candidate:")
    for g in ("short reactions", "gibberish"):
        for c in groups[g]:
            print(f"  {g[:5]:6} {c[:28]:28} judge {max(best[g, c]):.2f}  cosine {top[c][0][0]:.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step", choices=["embed", "judge"])
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    embed() if a.step == "embed" else judge(a.run)
