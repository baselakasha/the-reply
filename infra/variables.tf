variable "cloudflare_account_id" {
  type        = string
  description = "Cloudflare account id. tofu.sh sets it from CLOUDFLARE_ACCOUNT_ID."
}

variable "cloudflare_api_token" {
  type        = string
  sensitive   = true
  description = "Token with R2 Storage Edit and Vectorize Edit. tofu.sh sets it from TOFU_CLOUDFLARE_API_TOKEN."
}
