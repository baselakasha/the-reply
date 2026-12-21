#!/usr/bin/env bash
# Build build/lambda.zip for the AWS Lambda: the handler, numpy for Lambda's arm64 Linux, and the vectors.
#
#   scripts/build_lambda.sh [DATA_DIR]
#
# DATA_DIR holds vectors.npy, ids.json and meta.json (written by code/embed/export_lambda.py); it defaults to
# data/lambda. Without it the zip is built without vectors, which is enough for `infra-aws/tofu.sh plan` but not
# for a working site. numpy is installed for the Lambda runtime, not for this machine, so nothing here needs Docker.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${1:-$ROOT/data/lambda}"
OUT="$ROOT/build"
STAGE="$OUT/lambda"
PYTHON_VERSION="3.13" # keep in step with runtime in infra-aws/lambda.tf

rm -rf "$STAGE" "$OUT/lambda.zip"
mkdir -p "$STAGE/lambda_app/data"

# numpy built for Lambda (arm64 Linux), not for this machine.
(cd "$ROOT/code" && uv pip install --quiet --target "$STAGE" --python-version "$PYTHON_VERSION" \
  --python-platform aarch64-manylinux2014 --only-binary=:all: numpy)

cp "$ROOT/code/lambda_app/handler.py" "$STAGE/lambda_app/handler.py"
touch "$STAGE/lambda_app/__init__.py"
if [ -f "$DATA/vectors.npy" ]; then
  cp "$DATA/vectors.npy" "$DATA/ids.json" "$DATA/meta.json" "$STAGE/lambda_app/data/"
else
  echo "No vectors in $DATA: building without them (fine for a plan, not for a working site)" >&2
fi

# Smaller and faster to unpack: no bytecode caches, no test suites, no packaging metadata.
find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -rf "$STAGE"/numpy/tests "$STAGE"/numpy/*/tests "$STAGE"/*.dist-info "$STAGE"/bin

(cd "$STAGE" && zip -q -r -X "$OUT/lambda.zip" .)
echo "Built $OUT/lambda.zip ($(du -h "$OUT/lambda.zip" | cut -f1))"
