"""Embed every light article twice with BGE small: headline plus opening (as in production) and the headline alone.
Run in the torch environment (see docs/benchmark.md):  python -m benchmark.headline_embed
Needs benchmark.pool_export first. Writes data/benchmark/pool/vectors.npz.
"""
import json
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/pool"
MODEL = "BAAI/bge-small-en-v1.5"


def main():
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True).eval().to(device)
    texts = json.loads((OUT / "articles.json").read_text())
    ids = sorted(texts, key=int)
    def title(i):
        for folder in (OUT / "articles", DATA / "export/articles"):  # exported articles are not copied to the pool folder
            if (folder / f"{i}.json").exists():
                return json.loads((folder / f"{i}.json").read_text())["title"]
        raise FileNotFoundError(i)

    titles = [title(i) for i in ids]

    def encode(items):
        order = sorted(range(len(items)), key=lambda i: len(items[i]))
        out = np.empty((len(items), 384), dtype=np.float32)
        with torch.inference_mode():
            for n in range(0, len(order), 128):
                idx = order[n:n + 128]
                t = tok([items[j] for j in idx], padding=True, truncation=True, max_length=512, return_tensors="pt").to(device)
                out[idx] = torch.nn.functional.normalize(model(**t).last_hidden_state[:, 0], dim=1).cpu().numpy()
        return out

    content = encode([texts[i] for i in ids])
    headline = encode(titles)
    np.savez(OUT / "vectors.npz", ids=np.array(ids), content=content, headline=headline)
    print("saved", content.shape, headline.shape)


if __name__ == "__main__":
    main()
