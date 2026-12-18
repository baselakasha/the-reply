"""Embed the exported light articles with BGE small and rank them for every remark. Run in the torch environment
(see docs/benchmark.md):  python -m benchmark.pool_embed
"""
import json
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/pool"
MODEL = "BAAI/bge-small-en-v1.5"
TOP = 50


def main():
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True).eval().to(device)
    texts = json.loads((OUT / "articles.json").read_text())
    ids = sorted(texts, key=int)
    order = sorted(range(len(ids)), key=lambda i: len(texts[ids[i]]))
    vectors = np.empty((len(ids), 384), dtype=np.float32)
    with torch.inference_mode():
        for n in range(0, len(order), 64):
            idx = order[n:n + 64]
            t = tok([texts[ids[j]] for j in idx], padding=True, truncation=True, max_length=512, return_tensors="pt").to(device)
            vectors[idx] = torch.nn.functional.normalize(model(**t).last_hidden_state[:, 0], dim=1).cpu().numpy()
            if n % 1280 == 0:
                print(n, "/", len(ids), flush=True)
    with np.load(DATA / "benchmark/remarks/queries.npz") as f:
        queries = f["vectors"]
    comments = [t for g in json.loads((Path(__file__).with_name("remarks.json")).read_text()).values() for t in g]
    pools = json.loads((OUT / "pools.json").read_text())
    pos = {int(i): n for n, i in enumerate(ids)}
    matches = {}
    for name, members in pools.items():
        rows = np.array([pos[i] for i in members])
        sims = queries @ vectors[rows].T
        matches[name] = {c: [[float(sims[q, k]), str(members[k])] for k in np.argsort(-sims[q], kind="stable")[:TOP]]
                         for q, c in enumerate(comments)}
    (OUT / "matches.json").write_text(json.dumps(matches))
    print("saved", {k: len(v) for k, v in matches.items()})


if __name__ == "__main__":
    main()
