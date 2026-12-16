# The article files the Worker reads (one JSON file per article).
resource "cloudflare_r2_bucket" "articles" {
  account_id    = var.cloudflare_account_id
  name          = "the-reply-articles"
  location      = "WEUR"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true # the contents take about an hour to upload again
  }
}

# The vectors the Worker searches. 384 dimensions and cosine are what @cf/baai/bge-small-en-v1.5 produces.
# Cloudflare cannot change these two settings on an existing index, so a change here would have to replace it,
# and prevent_destroy refuses that on purpose: replacing it deletes all 12,500 vectors.
resource "restapi_object" "vectorize_index" {
  path         = "/accounts/${var.cloudflare_account_id}/vectorize/v2/indexes"
  id_attribute = "result/name"

  data = jsonencode({
    name        = "the-reply"
    description = ""
    config = {
      dimensions = 384
      metric     = "cosine"
    }
  })

  lifecycle {
    prevent_destroy = true
    # An index cannot be edited in place, and Cloudflare wraps every response in {"result": ...}, so an adopted
    # index never looks like the settings above. Ignore all in-place changes; the settings only matter at creation.
    ignore_changes = all
  }
}

# Cloudflare Web Analytics for the site: visits, with no cookies. The beacon script itself is in code/web/index.html
# (automatic injection does not reach pages a Worker serves from cached static assets), so auto_install stays off.
resource "cloudflare_web_analytics_site" "site" {
  account_id   = var.cloudflare_account_id
  zone_tag     = var.site_zone_id
  auto_install = false

  lifecycle {
    prevent_destroy = true # a new site gets a new token, which would have to be pasted into index.html again
  }
}

# The public token for the beacon tag in code/web/index.html. It is not a secret: it is in every page's HTML.
output "web_analytics_site_token" {
  value = cloudflare_web_analytics_site.site.site_token
}
