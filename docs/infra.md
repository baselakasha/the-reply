# Infrastructure (OpenTofu)

The Cloudflare R2 articles bucket, the Vectorize index and the Web Analytics site are declared in `infra/`. Wrangler still deploys the Worker code and bindings (including the Analytics Engine dataset); OpenTofu owns these three resources.

| File | What it does |
|---|---|
| `infra/main.tf` | `the-reply-articles` R2 bucket, `the-reply` Vectorize index (384 dimensions, cosine), Web Analytics site for `thereply.news` |
| `infra/providers.tf` | Providers (`cloudflare`, `restapi`) and the state backend |
| `infra/bootstrap.py` | One-off: creates the state bucket and the two scoped tokens |
| `infra/tofu.sh` | Runs OpenTofu in Docker (pinned image), reading credentials from `.env` or the environment |

## Where the state lives

In its own R2 bucket, `the-reply-tofu-state` (key `the-reply/terraform.tfstate`), with a lock file so two runs cannot overlap. The bucket is made by `bootstrap.py`, not by OpenTofu, because OpenTofu cannot create the place its own state is stored. It is deliberately not in the state.

## Credentials

`bootstrap.py` uses the broad `CLOUDFLARE_API_TOKEN` (needs *Account API Tokens: Edit*) to create two account tokens and write them to the root `.env`. The values are never printed, and tokens cannot be read back from Cloudflare.

| `.env` key | Token | Permissions |
|---|---|---|
| `TOFU_STATE_ACCESS_KEY_ID`, `TOFU_STATE_SECRET_ACCESS_KEY` | `the-reply-tofu-state` | R2 object read and write on the state bucket only. R2 S3 keys are derived from a token: the id is the access key, the SHA-256 of the token value is the secret. |
| `TOFU_CLOUDFLARE_API_TOKEN` | `the-reply-tofu-infra` | R2 Storage Edit, Vectorize Edit, and Account Settings Read and Write (account-wide; Web Analytics sites need the settings pair, and there is no narrower permission for it). |

If a token is lost, delete it in the dashboard (My Profile, API Tokens) and run `bootstrap.py` again. Running it again also brings an existing token's permissions up to date, without changing its value, so a new permission here needs no new secret.

## Everyday use

From the repo root (Docker must be running):

```bash
infra/tofu.sh plan
infra/tofu.sh apply
```

## The pipeline

`.github/workflows/infra.yml` runs the same commands in three stages: **validate** (format check and `tofu validate`), **plan**, then **apply**. It is manual only (Actions tab, Run workflow), runs only for the repository owner, and applies only if you tick "Apply". Apply plans again just before it changes anything; no plan file is saved, because a plan file contains the token values.

It needs four GitHub secrets: `CLOUDFLARE_ACCOUNT_ID` (already set) and the three `TOFU_*` values above:

```bash
bash -c 'set -a; . ./.env; set +a
for n in TOFU_CLOUDFLARE_API_TOKEN TOFU_STATE_ACCESS_KEY_ID TOFU_STATE_SECRET_ACCESS_KEY; do
  printf %s "${!n}" | gh secret set "$n"
done'
```

## Things to know

- **Vectorize has no provider resource** (Cloudflare provider 5.30), so the index goes through `Mastercard/restapi`. The index settings cannot be edited in place, so the resource ignores in-place changes and has `prevent_destroy`: replacing it would delete all 12,500 vectors.
- **Adopting resources that already exist** (the case on the original account): add `import` blocks, apply once, then delete them. The bucket id is `<account_id>/<bucket>/default`; the index id is `/accounts/<account_id>/vectorize/v2/indexes/the-reply`. Leave them out on a new account, where they would fail.
- **Web Analytics** (`cloudflare_web_analytics_site`) is the zone's visit counter. `auto_install` is off, because the beacon tag is in `code/web/index.html`. The tag's token is the `web_analytics_site_token` output (`infra/tofu.sh output web_analytics_site_token`). On a new account, apply creates the site and gives a new token to paste into `index.html`. The zone id is the `site_zone_id` variable. See [analytics.md](analytics.md).
- **Free-tier limits are account-wide.** This account also holds other projects' buckets and their own state. Never declare anything another state already manages.
- The state may contain resource ids but not tokens. `.env`, `*.tfstate*`, `.terraform/` and `backend.hcl` stay git-ignored.
