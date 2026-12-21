#!/usr/bin/env bash
# Run OpenTofu for the AWS side in Docker, so nothing needs installing and everyone gets the same version.
#
#   infra-aws/tofu.sh plan
#   infra-aws/tofu.sh apply
#
# Credentials come from the environment, or from the AWS_* lines of the root .env (read with grep, never sourced,
# so a typo in another line cannot print a secret). Run infra-aws/bootstrap.sh once first to create the state bucket.
set -euo pipefail

IMAGE="ghcr.io/opentofu/opentofu:1.13.11"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$HERE/../.env"

for name in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_DEFAULT_REGION BUDGET_ALERT_EMAIL; do
  if [ -z "${!name:-}" ] && [ -f "$ENV_FILE" ]; then
    value="$(grep -E "^$name=" "$ENV_FILE" | head -1 | cut -d= -f2- || true)"
    [ -n "$value" ] && export "$name=$value"
  fi
  [ -n "${!name:-}" ] || { echo "Missing $name (set it in the root .env)" >&2; exit 1; }
done
unset AWS_PROFILE

# The state bucket name contains the account id. This needs the AWS CLI; in CI the workflow passes TF_STATE_BUCKET.
ACCOUNT="${AWS_ACCOUNT_ID:-$(aws sts get-caller-identity --query Account --output text)}"
STATE_BUCKET="${TF_STATE_BUCKET:-the-reply-tofu-state-${ACCOUNT}}"
export AWS_REGION="$AWS_DEFAULT_REGION"
# Values are passed by name, so the secrets never appear on the command line.
export TF_VAR_account_id="$ACCOUNT"
export TF_VAR_alert_email="$BUDGET_ALERT_EMAIL"

TTY=""
[ -t 0 ] && TTY="-it"

# Keep init current (it is quick and idempotent), then run the command.
run() {
  docker run --rm $TTY --user "$(id -u):$(id -g)" \
    -v "$HERE/..":/repo -w /repo/infra-aws -e HOME=/tmp \
    -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_SESSION_TOKEN -e AWS_REGION -e TF_VAR_account_id -e TF_VAR_alert_email \
    "$IMAGE" "$@"
}

run init -input=false -no-color -backend-config="bucket=${STATE_BUCKET}" >/dev/null
run "$@"
