#!/usr/bin/env bash
# Run the real Lambda locally: the zip from scripts/build_lambda.sh, inside AWS's own Lambda image.
#
#   scripts/run_lambda_local.sh [DATA_DIR]      # then open http://127.0.0.1:8080/api/config
#
# This is as close to production as a laptop gets for the function itself: the same Python runtime, the same arm64
# build of numpy, the same /var/task layout, the same 512 MB memory limit, the same handler string. Bedrock and S3 are the
# real ones (your AWS key from the root .env is passed in), so a match costs about $0.000002. CloudFront and IAM are not
# emulated. It stops when you press Ctrl-C.
#
# Variables you can set: PORT (8080), JUDGE (false locally: the comment would leave for api.typesafe.ai),
# ORIGIN_SECRET (unset: no secret check, as there is no CloudFront here).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/.env"
IMAGE="public.ecr.aws/lambda/python:3.13" # keep in step with runtime in infra-aws/lambda.tf
NAME="the-reply-lambda-local"
PORT="${PORT:-8080}"

# Read only the AWS lines of .env (it is never sourced, so a typo elsewhere cannot print a secret).
for name in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_DEFAULT_REGION; do
  if [ -z "${!name:-}" ] && [ -f "$ENV_FILE" ]; then
    value="$(grep -E "^$name=" "$ENV_FILE" | head -1 | cut -d= -f2- || true)"
    [ -n "$value" ] && export "$name=$value"
  fi
  [ -n "${!name:-}" ] || { echo "Missing $name (set it in the root .env)" >&2; exit 1; }
done
unset AWS_PROFILE
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
export ARTICLES_BUCKET="${ARTICLES_BUCKET:-the-reply-articles-${ACCOUNT}}"

"$ROOT/scripts/build_lambda.sh" "${1:-$ROOT/data/lambda}"
TASK="$ROOT/build/task"
rm -rf "$TASK" && mkdir -p "$TASK" && unzip -q "$ROOT/build/lambda.zip" -d "$TASK"

docker rm -f "$NAME" >/dev/null 2>&1 || true
docker run -d --rm --name "$NAME" --platform linux/arm64 --memory 512m \
  -p 127.0.0.1:9000:8080 -v "$TASK":/var/task:ro \
  -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_DEFAULT_REGION -e AWS_REGION="$AWS_DEFAULT_REGION" -e ARTICLES_BUCKET \
  -e GENTLE_ONLY="${GENTLE_ONLY:-true}" -e MATCH_THRESHOLD="${MATCH_THRESHOLD:-0.40}" -e MATCH_POOL=8 -e MATCH_MARGIN=0 \
  -e MATCH_WIDE_MARGIN=0.15 -e JUDGE="${JUDGE:-false}" -e JUDGE_TIMEOUT=3 -e JUDGE_MIN="${JUDGE_MIN:-0.2}" \
  ${ORIGIN_SECRET:+-e ORIGIN_SECRET} \
  "$IMAGE" lambda_app.handler.handler >/dev/null
trap 'docker stop "$NAME" >/dev/null 2>&1 || true' EXIT INT TERM

echo "Lambda container up (logs: docker logs -f $NAME). Bridge on http://127.0.0.1:$PORT"
python3 "$ROOT/scripts/lambda_bridge.py" --port "$PORT" --lambda http://127.0.0.1:9000
