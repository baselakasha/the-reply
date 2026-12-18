"""Training comments and candidate articles for the embedding adapter. Run in the torch environment.

    python -m benchmark.adapter_data [--comments 1500] [--depth 12]

Takes one remark-like comment (not a question, not an interest statement) from each of N random articles' generated
reader comments, embeds it with BGE small, and lists the closest `depth` articles in the live index, leaving out the article
it was written for. Writes data/benchmark/adapter/pairs.json and queries.npz.
"""
import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/adapter"
MODEL = "BAAI/bge-small-en-v1.5"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--comments", type=int, default=1500)
    ap.add_argument("--depth", type=int, default=12)
    args = ap.parse_args()
    rows = [json.loads(line) for line in (DATA / "reader_comments/comments.jsonl").read_text().splitlines()]
    remarks = {c.strip().casefold() for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for c in g}
    random.seed(7)
    random.shuffle(rows)
    picked = []
    for r in rows:
        options = [c for c in r["comments"][:3] if "?" not in c and c.strip().casefold() not in remarks]  # remark, feeling, joke
        if options:
            picked.append((random.choice(options), r["id"]))
        if len(picked) == args.comments:
            break
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True).eval().to(device)
    texts = [c for c, _ in picked]
    with torch.inference_mode():
        t = tok(texts, padding=True, truncation=True, max_length=128, return_tensors="pt").to(device)
        queries = torch.nn.functional.normalize(model(**t).last_hidden_state[:, 0], dim=1).cpu().numpy()
    with np.load(DATA / "benchmark/pool/vectors.npz") as f:
        ids, content = f["ids"].tolist(), f["content"]
    live = json.loads((DATA / "benchmark/pool/pools.json").read_text())["fame_all"]
    pos = {int(i): n for n, i in enumerate(ids)}
    rows_ix = np.array([pos[i] for i in live])
    sims = queries @ content[rows_ix].T
    pairs = []
    for q, ((text, source), s) in enumerate(zip(picked, sims, strict=True)):
        hits = [k for k in np.argsort(-s, kind="stable")[:args.depth + 1] if live[k] != source][:args.depth]
        pairs.append(dict(comment=text, source=source, hits=[[float(s[k]), str(live[k])] for k in hits]))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pairs.json").write_text(json.dumps(pairs, ensure_ascii=False))
    np.savez(OUT / "queries.npz", vectors=queries)
    print(len(pairs), "comments,", sum(len(p["hits"]) for p in pairs), "pairs. e.g.", texts[:3])


if __name__ == "__main__":
    main()
