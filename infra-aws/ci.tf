# GitHub Actions signs in with OIDC: no AWS key is stored in GitHub. AWS trusts tokens that GitHub signs, and only
# for runs on main of this repository. Two roles: the-reply-ci ships code (deploy.yml); the-reply-infra runs OpenTofu
# (infra.yml, started by hand by the owner). The roles themselves are first created by an apply from a laptop.

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "ci_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${var.github_oidc_subject}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "ci" {
  name                 = "the-reply-ci"
  assume_role_policy   = data.aws_iam_policy_document.ci_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "ci" {
  statement {
    sid       = "UploadSite"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.site.arn}/*"]
  }
  statement {
    sid       = "ListSite"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.site.arn]
  }
  statement {
    sid       = "UpdateCode"
    actions   = ["lambda:UpdateFunctionCode", "lambda:GetFunction"]
    resources = [aws_lambda_function.api.arn]
  }
  statement {
    sid       = "FetchVectors"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.articles.arn}/vectors/*"]
  }
  statement {
    sid       = "ListVectors"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.articles.arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["vectors/*"]
    }
  }
  statement {
    sid       = "ClearCache"
    actions   = ["cloudfront:CreateInvalidation"]
    resources = [aws_cloudfront_distribution.site.arn]
  }
}

resource "aws_iam_role_policy" "ci" {
  name   = "the-reply-ci"
  role   = aws_iam_role.ci.id
  policy = data.aws_iam_policy_document.ci.json
}

# OpenTofu creates IAM roles and policies, so anything that can run it can grant itself anything: a narrower list of
# permissions would not make it safer. What protects it is the trust policy (main of this repository only) and the
# workflow's owner-only check.
resource "aws_iam_role" "infra" {
  name                 = "the-reply-infra"
  assume_role_policy   = data.aws_iam_policy_document.ci_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "infra_admin" {
  role       = aws_iam_role.infra.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

# The daily import (import.yml): read and grow the articles bucket, and embed with Titan. Nothing else.
resource "aws_iam_role" "import" {
  name                 = "the-reply-import"
  assume_role_policy   = data.aws_iam_policy_document.ci_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "import" {
  statement {
    sid       = "ReadIndex"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.articles.arn}/vectors/*"]
  }
  statement {
    sid       = "AddArticles"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.articles.arn}/vectors/*", "${aws_s3_bucket.articles.arn}/articles/*"]
  }
  statement {
    sid       = "Embed"
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:aws:bedrock:${var.region}::foundation-model/amazon.titan-embed-text-v2:0"]
  }
}

resource "aws_iam_role_policy" "import" {
  name   = "the-reply-import"
  role   = aws_iam_role.import.id
  policy = data.aws_iam_policy_document.import.json
}
