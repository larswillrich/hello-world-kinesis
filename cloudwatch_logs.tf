# The producer's stdout goes to CloudWatch Logs through the awslogs driver.
resource "aws_cloudwatch_log_group" "producer" {
  name              = "/ecs/producer"
  retention_in_days = var.log_retention_days
}

# On the EC2 launch type the awslogs driver runs on the host and uses the
# instance role, so the instance role needs permission to write to this group.
data "aws_iam_policy_document" "ecs-instance-logs" {
  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["${trimsuffix(aws_cloudwatch_log_group.producer.arn, ":*")}:*"]
  }
}

resource "aws_iam_role_policy" "ecs-instance-logs" {
  name   = "producer-logs"
  role   = aws_iam_role.ecs-instance-role.id
  policy = data.aws_iam_policy_document.ecs-instance-logs.json
}
