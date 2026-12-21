# The front door: /api/* goes to the Lambda, everything else is the React build in S3.
#
# Single-page-app routing is done by a CloudFront Function on the site behaviour only. The usual "send 404 to index.html"
# error setting would apply to every origin and turn the API's own 404 answers (no_match, not_found) into the web page.

locals {
  lambda_domain = regex("^https://([^/]+)/?$", aws_lambda_function_url.api.function_url)[0]
  # AWS-managed policies, referenced by id.
  cache_optimized         = "658327ea-f89d-4fab-a63d-7e88639e58f6" # CachingOptimized
  cache_disabled          = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # CachingDisabled
  origin_all_but_host     = "b689b0a8-53d0-40ab-baf2-68738e2966ac" # AllViewerExceptHostHeader
}

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "the-reply-site"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_function" "spa" {
  name    = "the-reply-spa"
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = <<-JS
    // A path with no file extension is a page of the React app: serve index.html and let the router take over.
    function handler(event) {
      var request = event.request;
      if (request.uri.indexOf('.') === -1) {
        request.uri = '/index.html';
      }
      return request;
    }
  JS
}

resource "aws_cloudfront_distribution" "site" {
  enabled             = true
  comment             = "The Reply"
  default_root_object = "index.html"
  http_version        = "http2and3"
  price_class         = "PriceClass_100" # Europe and North America: the cheapest set of edge locations
  aliases             = var.domain == "" ? [] : [var.domain]

  origin {
    origin_id                = "site"
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  origin {
    origin_id   = "api"
    domain_name = local.lambda_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }

    custom_header {
      name  = "x-origin-secret"
      value = random_password.origin_secret.result
    }
  }

  default_cache_behavior {
    target_origin_id       = "site"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = local.cache_optimized
    compress               = true

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa.arn
    }
  }

  ordered_cache_behavior {
    path_pattern             = "/api/*"
    target_origin_id         = "api"
    viewer_protocol_policy   = "https-only"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = local.cache_disabled
    origin_request_policy_id = local.origin_all_but_host
    compress                 = true
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    # Until var.domain is set, the distribution uses its own *.cloudfront.net certificate. After that it uses the issued one
    # (the validation resource only exists once var.domain is set, so one() is null before that).
    cloudfront_default_certificate = var.domain == ""
    acm_certificate_arn            = one(aws_acm_certificate_validation.site[*].certificate_arn)
    ssl_support_method             = var.domain == "" ? null : "sni-only"
    minimum_protocol_version       = var.domain == "" ? null : "TLSv1.2_2021"
  }
}
