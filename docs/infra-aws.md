# The Reply on AWS

`thereply.news` has been served by AWS since 21 December 2026. Cloudflare stays in front as the DNS and proxy (bot protection). The old Cloudflare Worker, R2 buckets and Vectorize index were deleted the same day.

```
Visitor -> Cloudflare (proxied CNAME) -> CloudFront -> S3 (React build)
                                                    -> /api/* -> Lambda -> Bedrock (Titan), S3 (articles), TypeSafe (judge)
```

Region is `eu-west-2` (London). The CloudFront certificate has to be in `us-east-1`, so there are two AWS providers.

| Path | What it does |
|---|---|
| `infra-aws/bootstrap.sh` | One-off: creates the S3 state bucket |
| `infra-aws/*.tf` | Buckets, Lambda and function URL, CloudFront, certificate, budget and cut-off action, GitHub OIDC role |
| `infra-aws/tofu.sh` | Runs OpenTofu in Docker (pinned image) |
| `code/lambda_app/handler.py` | The API |
| `code/embed/bedrock.py` | Embeds the articles with Titan into Postgres |
| `code/embed/export_lambda.py` | Writes the vector files and article JSON |
| `scripts/build_lambda.sh` | Builds `build/lambda.zip` |
| `scripts/run_lambda_local.sh` | Runs the zip in AWS's Lambda image, with real Bedrock and S3 |

## Credentials

Put these in the root `.env` (git-ignored):

```
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_DEFAULT_REGION=eu-west-2
BUDGET_ALERT_EMAIL=...   # where budget alerts go
TYPE_SAFE_KEY=...        # the judge key, copied into SSM below
```

The IAM user and its key are made by hand in the console. Everything else is in OpenTofu or the scripts.

## Building from nothing

From the repo root, with Docker running and the local database filled (see `rebuild-data.md`):

```bash
infra-aws/bootstrap.sh
(cd code && uv run python -m embed.bedrock && uv run python -m embed.export_lambda ../data/export)
scripts/build_lambda.sh
infra-aws/tofu.sh apply -var domain=          # also requests the certificate
```

Then, using the bucket names from `infra-aws/tofu.sh output`:

```bash
aws s3 sync data/export/articles s3://<articles_bucket>/articles/ --content-type application/json
(cd code/web && npm ci && npm run build)
aws s3 sync code/web/dist s3://<site_bucket>/ --delete --exclude index.html --cache-control "public,max-age=31536000,immutable"
aws s3 cp code/web/dist/index.html s3://<site_bucket>/index.html --cache-control no-cache
aws ssm put-parameter --name /the-reply/typesafe-api-key --type SecureString --overwrite --value "<TYPE_SAFE_KEY>"
```

## The domain

1. In Cloudflare DNS, add the CNAME from the `certificate_validation_record` output, **DNS only**. Keep it: AWS uses it to renew.
2. Once the certificate is `ISSUED`, run `infra-aws/tofu.sh apply`.
3. In Cloudflare DNS, add `CNAME @ -> <cloudfront domain>`, **proxied**. SSL/TLS mode is `full`. These records are added by hand.

## CI

| Workflow | When | Does | AWS role |
|---|---|---|---|
| `deploy.yml` | every push to `main`, or by hand | tests, builds, ships the Lambda code and the site, smoke tests, tags `v1.<commit count>` | `the-reply-ci` (ship code only) |
| `import.yml` | daily at 06:17 UTC, or by hand | adds new Conversation and Global Voices articles to S3, drops grim ones, then starts `deploy.yml` | `the-reply-import` (articles bucket and Titan only) |
| `infra.yml` | by hand, owner only, from `main` | validate, plan, then apply if ticked | `the-reply-infra` (administrator) |

Neither stores an AWS key. CI owns the Lambda's code and OpenTofu its settings: after a change to the handler or the vectors, push to `main`; `tofu apply` will not ship code.

One-off setup, after the first apply from a laptop:

```bash
aws s3 cp data/export/vectors.npy s3://<articles_bucket>/vectors/vectors.npy     # repeat after every re-embed
aws s3 cp data/export/ids.json    s3://<articles_bucket>/vectors/ids.json
aws s3 cp data/export/meta.json   s3://<articles_bucket>/vectors/meta.json
# The role ARNs hold the account id, so they are secrets: that keeps it out of the public run logs.
gh secret set AWS_DEPLOY_ROLE_ARN --body "$(infra-aws/tofu.sh output -raw ci_role_arn)"
gh secret set AWS_INFRA_ROLE_ARN --body "$(infra-aws/tofu.sh output -raw infra_role_arn)"
gh variable set CLOUDFRONT_DISTRIBUTION_ID --body "$(infra-aws/tofu.sh output -raw cloudfront_distribution_id)"
gh variable set SMOKE_URL --body "$(infra-aws/tofu.sh output -raw site_url)"
gh secret set BUDGET_ALERT_EMAIL        # paste the address when asked
gh secret set AWS_IMPORT_ROLE_ARN --body "$(infra-aws/tofu.sh output -raw import_role_arn)"
gh secret set TYPE_SAFE_KEY             # for the daily import's grim filter
# vectors/imported.json ({url: article id}) must also be in the articles bucket before the first import run
```

## Things to know

- **The CloudFront address is still open.** `*.cloudfront.net` skips Cloudflare's bot protection. Not yet locked down.
- **Matching.** Titan scores run lower than Cloudflare's: real remarks 0.21 to 0.64, gibberish 0.21 to 0.31. No cosine threshold separates them, so the judge decides. Without its key the Lambda falls back to the cosine pick.
- **Spending.** `the-reply-monthly` is a $5 budget. At 80% of actual spend a policy denying Bedrock is attached to the Lambda role. Billing data is up to about a day late. The account allows 10 concurrent Lambda executions.
- **Web Analytics** for `thereply.news` still runs on Cloudflare. It is no longer managed by any OpenTofu state; change it in the dashboard.
- State bucket: `the-reply-tofu-state-<account>`. `tofu.sh` passes the name with `-backend-config`.
