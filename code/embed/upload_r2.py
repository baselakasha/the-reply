"""Upload exported article JSON files to the R2 bucket through Cloudflare's REST API, in parallel.

    uv run python -m embed.upload_r2 EXPORT_DIR [--bucket the-reply-articles]

Reads CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN from the root .env (the token needs R2 edit; see
.env.example). Overwrites objects with the same key, so it is safe to re-run. Never prints credentials.
Cloudflare allows about 1,200 API calls per 5 minutes, so a full upload takes about an hour; throttled
files are retried, and --missing-only finishes whatever a throttled run left behind.
"""
import argparse
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx


def read_env(path: str) -> dict[str, str]:
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("export_dir", type=Path)
    ap.add_argument("--bucket", default="the-reply-articles")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--missing-only", action="store_true", help="list the bucket first and upload only what is absent")
    args = ap.parse_args()
    env = read_env(str(Path(__file__).resolve().parents[2] / ".env"))
    acct, token = env["CLOUDFLARE_ACCOUNT_ID"], env["CLOUDFLARE_API_TOKEN"]
    base = f"https://api.cloudflare.com/client/v4/accounts/{acct}/r2/buckets/{args.bucket}/objects/articles"
    files = sorted((args.export_dir / "articles").glob("*.json"))
    if args.missing_only:
        have, cursor = set(), None
        with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=60) as lister:
            while True:
                params = {"prefix": "articles/", "per_page": 1000, **({"cursor": cursor} if cursor else {})}
                r = lister.get(base.rsplit("/objects/", 1)[0] + "/objects", params=params)
                if r.status_code == 429 or not r.json().get("success"):
                    time.sleep(30)
                    continue
                data = r.json()
                have |= {o["key"].split("/", 1)[1] for o in data["result"]}
                info = data.get("result_info") or {}
                cursor = info.get("cursor")
                if not info.get("is_truncated") or not cursor:
                    break
        files = [f for f in files if f.name not in have]
        print(f"{len(have)} already in the bucket, {len(files)} missing", flush=True)

    def put(client: httpx.Client, f: Path) -> str | None:
        for attempt in range(6):
            try:
                r = client.put(f"{base}/{f.name}", content=f.read_bytes(), headers={"Content-Type": "application/json"})
                if r.status_code == 200:
                    return None
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(2 ** attempt)
                    continue
                return f"{f.name}: HTTP {r.status_code}"
            except httpx.HTTPError:
                time.sleep(2 ** attempt)
        return f"{f.name}: gave up"

    failed, t0 = [], time.time()
    with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=60,
                      limits=httpx.Limits(max_connections=args.workers)) as client, \
            ThreadPoolExecutor(args.workers) as pool:
        futs = [pool.submit(put, client, f) for f in files]
        for n, fut in enumerate(as_completed(futs), 1):
            if (err := fut.result()):
                failed.append(err)
            if n % 1000 == 0:
                print(f"  {n}/{len(files)} uploaded, {len(failed)} failed, {time.time() - t0:.0f}s", flush=True)
    print(f"finished: {len(files) - len(failed)}/{len(files)} uploaded in {time.time() - t0:.0f}s")
    for e in failed[:20]:
        print("FAILED", e)


if __name__ == "__main__":
    main()
