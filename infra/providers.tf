terraform {
  required_version = ">= 1.10.0" # use_lockfile in the S3 backend needs 1.10

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.0"
    }
    # The Cloudflare provider has no Vectorize resource, so the index is managed through Cloudflare's REST API.
    restapi = {
      source  = "Mastercard/restapi"
      version = "~> 3.0"
    }
  }

  # State lives in a Cloudflare R2 bucket (S3 compatible). The endpoint and keys come from the environment
  # (AWS_ENDPOINT_URL_S3, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY), which tofu.sh sets from .env. Nothing secret is in this file.
  backend "s3" {
    bucket = "the-reply-tofu-state"
    key    = "the-reply/terraform.tfstate"
    region = "auto"

    use_lockfile                = true # a lock file in the bucket stops two runs at once
    use_path_style              = true
    skip_credentials_validation = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_s3_checksum            = true
  }
}

provider "cloudflare" {
  api_token = var.cloudflare_api_token
}

provider "restapi" {
  uri                  = "https://api.cloudflare.com/client/v4"
  write_returns_object = true
  headers = {
    Authorization = "Bearer ${var.cloudflare_api_token}"
    Content-Type  = "application/json"
  }
}
