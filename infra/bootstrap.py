"""Bootstrap for OpenTofu: the state bucket and the two API tokens it needs.

OpenTofu cannot create its own state bucket or the keys it stores state with, so this
script does it once, using the broad CLOUDFLARE_API_TOKEN from the root .env (it needs
"Account API Tokens: Edit"). Run it from the repo root:

    uv run --no-project infra/bootstrap.py

It is safe to run again: it reuses the bucket, never creates a token twice, and brings the permissions of an
existing token up to date (so adding a permission here needs no new token and no new secret).
The secrets are written to the root .env and are never printed.
"""

import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
API = "https://api.cloudflare.com/client/v4"

STATE_BUCKET = "the-reply-tofu-state"
STATE_TOKEN_NAME = "the-reply-tofu-state"
INFRA_TOKEN_NAME = "the-reply-tofu-infra"

# Permission group ids are the same for every account (they come from /tokens/permission_groups).
R2_ITEM_WRITE = "Workers R2 Storage Bucket Item Write"  # read + write objects, scoped to one bucket
R2_STORAGE_WRITE = "Workers R2 Storage Write"  # create and manage buckets
VECTORIZE_WRITE = "Vectorize Write"
SETTINGS_READ = "Account Settings Read"  # Web Analytics sites are managed through these two (found by trying them)
SETTINGS_WRITE = "Account Settings Write"


def read_env() -> dict[str, str]:
    values = {}
    for line in ENV_FILE.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def set_env(key: str, value: str) -> None:
    lines = ENV_FILE.read_text().splitlines()
    for i, line in enumerate(lines):
        if line.partition("=")[0].strip() == key:
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    ENV_FILE.write_text("\n".join(lines) + "\n")
    ENV_FILE.chmod(0o600)


def call(method: str, path: str, token: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        return json.load(error)


def must(result: dict, what: str) -> dict:
    if not result.get("success"):
        sys.exit(f"{what} failed: {result.get('errors')}")
    return result["result"]


def main() -> None:
    env = read_env()
    broad = env.get("CLOUDFLARE_API_TOKEN") or sys.exit("CLOUDFLARE_API_TOKEN is missing from .env")
    account = env.get("CLOUDFLARE_ACCOUNT_ID") or sys.exit("CLOUDFLARE_ACCOUNT_ID is missing from .env")

    # 1. The state bucket.
    buckets = must(call("GET", f"/accounts/{account}/r2/buckets", broad), "Listing buckets")["buckets"]
    if any(b["name"] == STATE_BUCKET for b in buckets):
        print(f"bucket {STATE_BUCKET}: already exists")
    else:
        must(call("POST", f"/accounts/{account}/r2/buckets", broad, {"name": STATE_BUCKET}), "Creating the state bucket")
        print(f"bucket {STATE_BUCKET}: created")

    groups = {g["name"]: g["id"] for g in must(call("GET", f"/accounts/{account}/tokens/permission_groups", broad), "Listing permission groups")}
    tokens = must(call("GET", f"/accounts/{account}/tokens", broad), "Listing tokens")
    existing = {t["name"] for t in tokens}

    def sync_permissions(name: str, policy: dict) -> None:
        """Make an existing token's permissions match the policy. The token value does not change."""
        token = next((t for t in tokens if t["name"] == name), None)
        if token is None:
            return
        have = {g["id"] for p in token["policies"] for g in p["permission_groups"]}
        want = {g["id"] for g in policy["permission_groups"]}
        if have == want:
            return
        must(call("PUT", f"/accounts/{account}/tokens/{token['id']}", broad, {"name": name, "policies": [policy]}), f"Updating token {name}")
        print(f"token {name}: permissions updated")

    def make_token(name: str, env_keys: tuple[str, ...], policy: dict) -> dict | None:
        if all(env.get(k) for k in env_keys):
            sync_permissions(name, policy)
            print(f"token {name}: already in .env, left alone")
            return None
        if name in existing:
            sys.exit(f"A token called {name} exists but .env has no value for it. Tokens cannot be read back: delete it in the dashboard (My Profile > API Tokens > Account API Tokens) and run this again.")
        created = must(call("POST", f"/accounts/{account}/tokens", broad, {"name": name, "policies": [policy]}), f"Creating token {name}")
        print(f"token {name}: created")
        return created

    # 2. State token: read and write objects in the state bucket only. R2 S3 keys come from a token:
    #    access key id = the token id, secret access key = the SHA-256 of the token value.
    state = make_token(
        STATE_TOKEN_NAME,
        ("TOFU_STATE_ACCESS_KEY_ID", "TOFU_STATE_SECRET_ACCESS_KEY"),
        {
            "effect": "allow",
            "resources": {f"com.cloudflare.edge.r2.bucket.{account}_default_{STATE_BUCKET}": "*"},
            "permission_groups": [{"id": groups[R2_ITEM_WRITE]}],
        },
    )
    if state:
        set_env("TOFU_STATE_ACCESS_KEY_ID", state["id"])
        set_env("TOFU_STATE_SECRET_ACCESS_KEY", hashlib.sha256(state["value"].encode()).hexdigest())

    # 3. Infra token: what the Cloudflare provider needs to manage buckets, the Vectorize index and Web Analytics.
    infra = make_token(
        INFRA_TOKEN_NAME,
        ("TOFU_CLOUDFLARE_API_TOKEN",),
        {
            "effect": "allow",
            "resources": {f"com.cloudflare.api.account.{account}": "*"},
            "permission_groups": [{"id": groups[n]} for n in (R2_STORAGE_WRITE, VECTORIZE_WRITE, SETTINGS_READ, SETTINGS_WRITE)],
        },
    )
    if infra:
        set_env("TOFU_CLOUDFLARE_API_TOKEN", infra["value"])

    print("Done. The secrets are in .env (not printed).")


if __name__ == "__main__":
    os.umask(0o077)
    main()
