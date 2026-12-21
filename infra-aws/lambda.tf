# The API: one Python Lambda (code/lambda_app/handler.py) behind a function URL. CloudFront is the only intended caller.
#
# The zip is built outside OpenTofu by scripts/build_lambda.sh (handler, numpy for Lambda's arm64 Linux, and the vectors).
# Run it before plan or apply; the zip is git-ignored.

locals {
  lambda_zip = "${path.module}/../build/lambda.zip"
  param_name = "/the-reply/typesafe-api-key"
}

# CloudFront adds this header on every API request and the handler refuses requests without it, so the function URL
# (which has to be public) cannot be used to skip CloudFront. It is in the state and in the function's settings.
resource "random_password" "origin_secret" {
  length  = 40
  special = false
}

# The judge's key. OpenTofu makes the empty parameter; the value is set once by hand and never enters the state:
#   aws ssm put-parameter --name /the-reply/typesafe-api-key --type SecureString --overwrite --value "$TYPE_SAFE_KEY"
resource "aws_ssm_parameter" "typesafe_key" {
  name  = local.param_name
  type  = "SecureString"
  value = "unset"

  lifecycle {
    ignore_changes = [value]
  }
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/the-reply-api"
  retention_in_days = 30 # the free 5 GB a month is far more than this needs; old logs are only a cost
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api" {
  name               = "the-reply-api"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

data "aws_iam_policy_document" "api" {
  statement {
    sid       = "WriteLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.api.arn}:*"]
  }
  statement {
    sid       = "EmbedWithTitan"
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:aws:bedrock:${var.region}::foundation-model/amazon.titan-embed-text-v2:0"]
  }
  statement {
    sid       = "ReadArticles"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.articles.arn}/*"]
  }
  statement {
    sid       = "ListArticles"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.articles.arn]
  }
  statement {
    sid       = "ReadJudgeKey"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.typesafe_key.arn]
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "the-reply-api"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

resource "aws_lambda_function" "api" {
  function_name = "the-reply-api"
  role          = aws_iam_role.api.arn
  runtime       = "python3.13"
  architectures = ["arm64"] # cheaper and faster than x86; the zip is built for it
  handler       = "lambda_app.handler.handler"
  memory_size   = 1024 # uses about 290 MB; the rest buys CPU (it scales with memory), which halves the cold start
  timeout       = 15   # embed plus the judge's 3 second limit, with margin

  # The zip is only used to create the function. After that the code belongs to the deploy workflow, so an apply never
  # overwrites what CI shipped (and the infra workflow needs no zip).
  filename         = local.lambda_zip
  source_code_hash = try(filebase64sha256(local.lambda_zip), null)

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }

  environment {
    variables = {
      ARTICLES_BUCKET        = aws_s3_bucket.articles.bucket
      ORIGIN_SECRET          = random_password.origin_secret.result
      TYPESAFE_API_KEY_PARAM = local.param_name
      GENTLE_ONLY            = tostring(var.gentle_only)
      MATCH_THRESHOLD        = tostring(var.match_threshold)
      MATCH_POOL             = "8"
      MATCH_MARGIN           = "0"
      MATCH_WIDE_MARGIN      = "0.15"
      JUDGE                  = tostring(var.judge)
      JUDGE_TIMEOUT          = "3"
      JUDGE_MIN              = tostring(var.judge_min)
    }
  }

  depends_on = [aws_cloudwatch_log_group.api, aws_iam_role_policy.api]
}

resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"
}

# A function URL with no sign-in needs both permissions (AWS has required the second since October 2025).
resource "aws_lambda_permission" "url_public" {
  statement_id           = "FunctionURLAllowPublicAccess"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.api.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "url_invoke" {
  statement_id             = "FunctionURLInvokeAllowPublicAccess"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.api.function_name
  principal                = "*"
  invoked_via_function_url = true
}
