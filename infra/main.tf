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
