# The cut-off. When actual spend reaches 80% of the budget ($4 of $5), AWS attaches a policy that denies the Lambda
# its Bedrock calls, so the one thing that can run up a bill stops. The site keeps answering with errors on /api/match
# until you detach the policy (IAM, role the-reply-api, Permissions) or the month ends and you do it by hand.
#
# Billing data lags by up to about a day, so this is a brake and not a wall. The account's own limit of 10 concurrent
# Lambda executions is the other brake: it caps how fast Bedrock calls can pile up in the first place.

data "aws_iam_policy_document" "deny_bedrock" {
  statement {
    effect    = "Deny"
    actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "deny_bedrock" {
  name   = "the-reply-deny-bedrock"
  policy = data.aws_iam_policy_document.deny_bedrock.json
}

data "aws_iam_policy_document" "budget_action_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.account_id]
    }
  }
}

resource "aws_iam_role" "budget_action" {
  name               = "the-reply-budget-action"
  assume_role_policy = data.aws_iam_policy_document.budget_action_trust.json
}

# Budgets runs the action as this role, which may attach and detach only the one policy, on the one role.
data "aws_iam_policy_document" "budget_action" {
  statement {
    actions   = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
    resources = [aws_iam_role.api.arn, aws_iam_role.import.arn]
    condition {
      test     = "ArnEquals"
      variable = "iam:PolicyARN"
      values   = [aws_iam_policy.deny_bedrock.arn]
    }
  }
}

resource "aws_iam_role_policy" "budget_action" {
  name   = "the-reply-budget-action"
  role   = aws_iam_role.budget_action.id
  policy = data.aws_iam_policy_document.budget_action.json
}

resource "aws_budgets_budget_action" "cut_off_bedrock" {
  budget_name        = aws_budgets_budget.monthly.name
  action_type        = "APPLY_IAM_POLICY"
  approval_model     = "AUTOMATIC"
  notification_type  = "ACTUAL"
  execution_role_arn = aws_iam_role.budget_action.arn

  action_threshold {
    action_threshold_type  = "PERCENTAGE"
    action_threshold_value = 80
  }

  definition {
    iam_action_definition {
      policy_arn = aws_iam_policy.deny_bedrock.arn
      roles      = [aws_iam_role.api.name, aws_iam_role.import.name]
    }
  }

  subscriber {
    subscription_type = "EMAIL"
    address           = var.alert_email
  }

  depends_on = [aws_iam_role_policy.budget_action]
}
