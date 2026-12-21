# The site's own certificate. CloudFront only accepts certificates from us-east-1, hence the aliased provider.
# Cloudflare sits in front of CloudFront and connects to it over HTTPS under this name, so the certificate is needed even
# though visitors reach the site through Cloudflare.
#
# Two steps, because validation needs a DNS record that lives in Cloudflare:
#   1. apply with var.domain empty: the certificate is requested, and the output certificate_validation_record says what
#      to add in Cloudflare DNS (type CNAME, DNS only, not proxied);
#   2. once AWS has issued it, set domain = "thereply.news" and apply again: the distribution gets the alias and the certificate.

resource "aws_acm_certificate" "site" {
  provider          = aws.us_east_1
  domain_name       = var.site_domain
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

# Waits until the validation record exists and AWS has issued the certificate. Only used once var.domain is set.
resource "aws_acm_certificate_validation" "site" {
  count           = var.domain == "" ? 0 : 1
  provider        = aws.us_east_1
  certificate_arn = aws_acm_certificate.site.arn
}

output "certificate_validation_record" {
  description = "The CNAME to add in Cloudflare DNS (DNS only) so AWS can validate the certificate."
  value = {
    for o in aws_acm_certificate.site.domain_validation_options : o.domain_name => {
      type  = o.resource_record_type
      name  = o.resource_record_name
      value = o.resource_record_value
    }
  }
}
