"""Embed generated reader comments locally and rank articles for every benchmark comment.

Run in the isolated torch environment (see docs/benchmark.md).
Variants, all over the same 12,450 articles:
  original  headline + opening (today's representation, local BGE)
  replies   mean of the article's generated reader comments (one vector per article, free-plan size)
  blend     70% replies + 30% original, renormalised (one vector per article, free-plan size)
  best      best single generated comment per article (five vectors per article, needs a paid plan)
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "benchmark/replies"
MODEL = "BAAI/bge-small-en-v1.5"
BLEND = 0.7
TOP = 50


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    output = DATA / "benchmark/remarks"
    output.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True).eval().to(device)

    @torch.inference_mode()
    def encode(name, texts, article_ids=None):
        path = (OUT if name == "reader_comments" else output) / f"{name}.npz"
        inputs = [MODEL, model.config._commit_hash]
        if article_ids is not None:
            path = DATA / "benchmark/summaries/original.npz"
            path.parent.mkdir(parents=True, exist_ok=True)
            inputs.append(article_ids)
        digest = hashlib.sha256(json.dumps([*inputs, texts]).encode()).hexdigest()
        if path.exists():
            with np.load(path) as stored:
                if stored["digest"].item() == digest:
                    return stored["vectors"]
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vectors = np.empty((len(texts), 384), dtype=np.float32)
        for i in range(0, len(order), 64):
            idx = order[i:i + 64]
            tokens = tokenizer([texts[j] for j in idx], padding=True, truncation=True,
                               max_length=512, return_tensors="pt").to(device)
            cls = model(**tokens).last_hidden_state[:, 0]
            vectors[idx] = torch.nn.functional.normalize(cls, dim=1).cpu().numpy()
        metadata = {"ids": article_ids} if article_ids is not None else {}
        np.savez(path.with_suffix(".tmp.npz"), vectors=vectors, digest=digest, model=MODEL,
                 revision=model.config._commit_hash, **metadata)
        path.with_suffix(".tmp.npz").replace(path)
        print(name, vectors.shape, flush=True)
        return vectors

    articles = output / "articles.json"
    if articles.exists():
        texts = json.loads(articles.read_text())
        ids = sorted(texts, key=int)
        original = encode("original", [texts[k] for k in ids], ids)
    else:
        with np.load(DATA / "benchmark/summaries/original.npz") as f:
            ids, original = f["ids"].tolist(), f["vectors"]
            if str(f["revision"]) != model.config._commit_hash:
                raise ValueError("Original index was built with a different BGE revision")
    rows = {str(r["id"]): r["comments"]
            for r in map(json.loads, (DATA / "reader_comments/comments.jsonl").read_text().splitlines())}
    if set(rows) != set(ids):
        raise ValueError("Generated comments do not cover the same articles as the original index")
    per = len(rows[ids[0]])
    flat = [c for i in ids for c in rows[i]]
    each = encode("reader_comments", flat).reshape(len(ids), per, 384)

    replies = each.mean(axis=1)
    replies /= np.linalg.norm(replies, axis=1, keepdims=True)
    blend = BLEND * replies + (1 - BLEND) * original
    blend /= np.linalg.norm(blend, axis=1, keepdims=True)

    groups = json.loads(Path(__file__).with_name("remarks.json").read_text())
    comments = [text for group in groups.values() for text in group]
    queries = encode("queries", comments)

    def ranked(scores):
        return {q: [[float(row[i]), ids[i]] for i in np.argsort(-row, kind="stable")[:TOP]]
                for q, row in zip(comments, scores, strict=True)}

    matches = {name: ranked(queries @ m.T) for name, m in
               {"original": original, "replies": replies, "blend": blend}.items()}
    matches["best"] = ranked(np.einsum("qd,apd->qap", queries, each).max(axis=2))
    (output / "matches.json").write_text(json.dumps(matches))
    print("saved", output / "matches.json", {k: len(v) for k, v in matches.items()})


if __name__ == "__main__":
    main()
