#!/usr/bin/env bash
# Run OpenTofu in Docker, so nothing needs installing and everyone gets the same version.
#
#   infra/tofu.sh plan
#   infra/tofu.sh apply
#
# Credentials come from the environment, or from the root .env if there is one (see infra/bootstrap.py).
set -euo pipefail

IMAGE="ghcr.io/opentofu/opentofu:1.13.11"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -f "$HERE/../.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$HERE/../.env"
  set +a
fi

for name in CLOUDFLARE_ACCOUNT_ID TOFU_CLOUDFLARE_API_TOKEN TOFU_STATE_ACCESS_KEY_ID TOFU_STATE_SECRET_ACCESS_KEY; do
  [ -n "${!name:-}" ] || { echo "Missing $name. Run: uv run --no-project infra/bootstrap.py" >&2; exit 1; }
done

# Values are passed by name, so the secrets never appear on the command line.
export TF_VAR_cloudflare_account_id="$CLOUDFLARE_ACCOUNT_ID"
export TF_VAR_cloudflare_api_token="$TOFU_CLOUDFLARE_API_TOKEN"
export AWS_ACCESS_KEY_ID="$TOFU_STATE_ACCESS_KEY_ID"
export AWS_SECRET_ACCESS_KEY="$TOFU_STATE_SECRET_ACCESS_KEY"
export AWS_ENDPOINT_URL_S3="https://${CLOUDFLARE_ACCOUNT_ID}.r2.cloudflarestorage.com"
export AWS_REGION=auto

TTY=""
[ -t 0 ] && TTY="-it"

# Keep init current (it is quick and idempotent), then run the command.
run() {
  docker run --rm $TTY --user "$(id -u):$(id -g)" \
    -v "$HERE":/infra -w /infra -e HOME=/tmp \
    -e TF_VAR_cloudflare_account_id -e TF_VAR_cloudflare_api_token \
    -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_ENDPOINT_URL_S3 -e AWS_REGION \
    "$IMAGE" "$@"
}

run init -input=false -no-color >/dev/null
run "$@"
