output "stream_name" {
  description = "Name of the Kinesis data stream."
  value       = aws_kinesis_stream.test_stream.name
}

output "stream_arn" {
  description = "ARN of the Kinesis data stream."
  value       = aws_kinesis_stream.test_stream.arn
}

output "ecs_cluster_name" {
  description = "Name of the ECS cluster."
  value       = aws_ecs_cluster.myCluster.name
}

output "ecs_service_name" {
  description = "Name of the ECS service that runs the producer."
  value       = aws_ecs_service.service.name
}

output "task_role_arn" {
  description = "ARN of the IAM role the producer container assumes."
  value       = aws_iam_role.ecs-task-role.arn
}

output "producer_log_group" {
  description = "CloudWatch log group that receives the producer's output."
  value       = aws_cloudwatch_log_group.producer.name
}
