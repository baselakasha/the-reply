variable "cloudflare_account_id" {
  type        = string
  description = "Cloudflare account id. tofu.sh sets it from CLOUDFLARE_ACCOUNT_ID."
}

variable "cloudflare_api_token" {
  type        = string
  sensitive   = true
  description = "Token with R2 Storage Edit and Vectorize Edit. tofu.sh sets it from TOFU_CLOUDFLARE_API_TOKEN."
}

variable "site_zone_id" {
  type        = string
  default     = "c559ac836a5df165d13d589ba16e09de"
  description = "Id of the thereply.news zone on this Cloudflare account (an identifier, not a secret). Dashboard: the zone's Overview page, API section."
}
