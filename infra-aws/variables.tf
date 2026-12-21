variable "account_id" {
  description = "The AWS account id. tofu.sh sets it (TF_VAR_account_id); the budget import needs it."
  type        = string
}

variable "alert_email" {
  description = "Where budget alerts go. Private: tofu.sh reads BUDGET_ALERT_EMAIL from the root .env (git-ignored)."
  type        = string
  sensitive   = true
}

variable "monthly_budget_usd" {
  description = "Monthly spend limit in US dollars for the whole account."
  type        = number
  default     = 5
}

variable "gentle_only" {
  description = "true: readers only see light stories and the UI has no Gentle switch."
  type        = bool
  default     = true
}

variable "match_threshold" {
  description = "Lowest cosine score that counts as a match when the judge is off or failed. Titan scores run lower than Cloudflare's: real remarks 0.21 to 0.64 (median about 0.28), gibberish 0.21 to 0.31, so no value separates them and the judge has to decide. 0.25 only drops the weakest."
  type        = number
  default     = 0.25
}

variable "judge" {
  description = "Read candidates with TypeSafe's Jev (the comment is sent to api.typesafe.ai). Needs the SSM parameter set (see lambda.tf)."
  type        = bool
  default     = true
}

variable "judge_min" {
  description = "With the judge on, the lowest judge average that counts as a match."
  type        = number
  default     = 0.2
}

variable "domain" {
  description = "The site's own domain on the distribution. Empty: use only the *.cloudfront.net address. On a new account apply with -var domain= first, so the certificate can be validated (see acm.tf)."
  type        = string
  default     = "thereply.news"
}

variable "site_domain" {
  description = "The domain the certificate is requested for. The certificate is always requested; var.domain decides when it is used."
  type        = string
  default     = "thereply.news"
}

variable "github_oidc_subject" {
  description = "Start of the OIDC subject of the repository whose Actions may sign in. GitHub includes numeric ids for newer repositories: gh api repos/OWNER/REPO/actions/oidc/customization/sub (sub_claim_prefix)."
  type        = string
  default     = "repo:baselakasha@26308929/the-reply@1497003971"
}

variable "region" {
  description = "Region for Lambda, S3 and Bedrock. Titan Text Embeddings V2 must be available there."
  type        = string
  default     = "eu-west-2"
}
