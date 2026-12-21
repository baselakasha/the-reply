# The monthly spend alarm. It covers the whole account, not one service, so a surprise in S3 or CloudFront shows up too.
#
# AWS Budgets only reports; billing data arrives up to about a day late. The real brakes are the Lambda concurrency cap
# and the cut-off action (added with the Lambda role, see docs/infra-aws.md). This is the alarm behind them.

# A budget made in the console from the "AI cost" template ("Monthly budget") cannot be turned into a whole-account
# budget: AWS insists it stays an AI cost budget. So this is a new one; delete the console one by hand.
resource "aws_budgets_budget" "monthly" {
  name         = "the-reply-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Early warning, near the limit, the limit itself, and a forecast that says the limit will be passed.
  dynamic "notification" {
    for_each = [
      { threshold = 20, type = "ACTUAL" },
      { threshold = 80, type = "ACTUAL" },
      { threshold = 100, type = "ACTUAL" },
      { threshold = 100, type = "FORECASTED" },
    ]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value.threshold
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value.type
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
