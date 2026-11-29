# IAM role used by the containers themselves (boto3 inside the producer).
# Without it the producer only has the EC2 instance role, which does not grant
# kinesis:PutRecord.

data "aws_iam_policy_document" "ecs-task-assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ecs-task-role" {
  name               = "ecs-task-role"
  path               = "/"
  assume_role_policy = data.aws_iam_policy_document.ecs-task-assume.json
}

data "aws_iam_policy_document" "kinesis-producer" {
  statement {
    actions   = ["kinesis:PutRecord"]
    resources = [aws_kinesis_stream.test_stream.arn]
  }
}

resource "aws_iam_role_policy" "ecs-task-kinesis" {
  name   = "kinesis-producer"
  role   = aws_iam_role.ecs-task-role.id
  policy = data.aws_iam_policy_document.kinesis-producer.json
}
