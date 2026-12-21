#!/usr/bin/env bash
# One-off: create the S3 bucket that holds OpenTofu's state for the AWS side.
#
#   infra-aws/bootstrap.sh
#
# OpenTofu cannot create the place its own state is stored, so this bucket is made here and is deliberately not
# in the state. Safe to re-run: every step is idempotent. Reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and
# AWS_DEFAULT_REGION from the root .env (only those three lines; the file is never sourced, so nothing is echoed).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$HERE/../.env"

env_value() { grep -E "^$1=" "$ENV_FILE" | head -1 | cut -d= -f2- || true; }

for name in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_DEFAULT_REGION; do
  if [ -z "${!name:-}" ] && [ -f "$ENV_FILE" ]; then
    value="$(env_value "$name")"
    [ -n "$value" ] && export "$name=$value"
  fi
  [ -n "${!name:-}" ] || { echo "Missing $name (set it in the root .env)" >&2; exit 1; }
done
unset AWS_PROFILE

ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
# S3 bucket names are global, so the account id makes the name unique to this account.
BUCKET="the-reply-tofu-state-${ACCOUNT}"
REGION="$AWS_DEFAULT_REGION"

if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "Bucket $BUCKET already exists"
else
  aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
    --create-bucket-configuration "LocationConstraint=$REGION" >/dev/null
  echo "Created bucket $BUCKET in $REGION"
fi

# Keep every version of the state, so a bad apply can be undone.
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
# The state can hold resource ids, so the bucket is never public.
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
# Encrypt at rest with S3-managed keys (free).
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
# Old state versions would otherwise pile up and slowly cost money.
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" --lifecycle-configuration \
  '{"Rules":[{"ID":"expire-old-state-versions","Status":"Enabled","Filter":{},"NoncurrentVersionExpiration":{"NoncurrentDays":30},"AbortIncompleteMultipartUpload":{"DaysAfterInitiation":7}}]}'

echo "State bucket ready: $BUCKET ($REGION)"
