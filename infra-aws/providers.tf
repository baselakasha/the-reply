terraform {
  required_version = ">= 1.10.0" # use_lockfile in the S3 backend needs 1.10

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }

  # State lives in an S3 bucket made by bootstrap.sh. Backend blocks cannot use variables, so the bucket name
  # (it contains the account id) is passed by tofu.sh with -backend-config. Nothing secret is in this file.
  backend "s3" {
    key          = "the-reply/terraform.tfstate"
    region       = "eu-west-2"
    use_lockfile = true # a lock file in the bucket stops two runs at once
    encrypt      = true
  }
}

# Everything lives in the region from var.region (eu-west-2, London) except the CloudFront certificate.
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "the-reply"
    }
  }
}

# CloudFront only accepts ACM certificates from us-east-1, whatever region the rest of the stack uses.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"

  default_tags {
    tags = {
      project = "the-reply"
    }
  }
}
