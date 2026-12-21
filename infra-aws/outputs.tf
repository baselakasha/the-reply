output "site_url" {
  description = "Where the site answers until a custom domain is switched over."
  value       = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "articles_bucket" {
  value = aws_s3_bucket.articles.bucket
}

output "site_bucket" {
  value = aws_s3_bucket.site.bucket
}

output "lambda_function" {
  value = aws_lambda_function.api.function_name
}

output "cloudfront_distribution_id" {
  value = aws_cloudfront_distribution.site.id
}

output "ci_role_arn" {
  description = "GitHub repository variable AWS_DEPLOY_ROLE_ARN (deploy.yml)."
  value       = aws_iam_role.ci.arn
}

output "import_role_arn" {
  description = "GitHub repository variable AWS_IMPORT_ROLE_ARN (import.yml)."
  value       = aws_iam_role.import.arn
}

output "infra_role_arn" {
  description = "GitHub repository variable AWS_INFRA_ROLE_ARN (infra.yml)."
  value       = aws_iam_role.infra.arn
}
