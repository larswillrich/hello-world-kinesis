resource "aws_kinesis_stream" "test_stream" {
  name             = var.stream_name
  shard_count      = var.stream_shard_count
  retention_period = var.stream_retention_hours

  shard_level_metrics = [
    "IncomingBytes",
    "OutgoingBytes",
  ]

  tags = {
    Environment = "test"
  }
}
