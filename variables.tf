variable "aws_region" {
  description = "AWS region for all resources."
  type        = string
  default     = "eu-west-1"
}

variable "availability_zone" {
  description = "Availability zone of the ECS Auto Scaling group. Must belong to aws_region."
  type        = string
  default     = "eu-west-1c"
}

variable "allowed_ssh_cidrs" {
  description = "IPv4 CIDR blocks allowed to open SSH (port 22) to the EC2 instances. Empty list = no SSH access."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for cidr in var.allowed_ssh_cidrs : can(cidrnetmask(cidr))])
    error_message = "Every entry in allowed_ssh_cidrs must be an IPv4 CIDR block, e.g. 203.0.113.10/32."
  }
}

variable "stream_name" {
  description = "Name of the Kinesis data stream the producer writes to."
  type        = string
  default     = "terraform-kinesis-test"

  validation {
    condition     = can(regex("^[a-zA-Z0-9_.-]{1,128}$", var.stream_name))
    error_message = "Kinesis stream names are 1 to 128 characters: letters, digits, '_', '.' and '-'."
  }
}

variable "stream_shard_count" {
  description = "Number of shards. Each shard accepts 1 MB/s or 1000 records/s."
  type        = number
  default     = 1

  validation {
    condition     = var.stream_shard_count >= 1 && floor(var.stream_shard_count) == var.stream_shard_count
    error_message = "stream_shard_count must be a whole number of at least 1."
  }
}

variable "stream_retention_hours" {
  description = "How long records stay in the stream, in hours (24 to 8760)."
  type        = number
  default     = 48

  validation {
    condition     = var.stream_retention_hours >= 24 && var.stream_retention_hours <= 8760
    error_message = "stream_retention_hours must be between 24 and 8760."
  }
}

variable "producer_image" {
  description = "Container image of the producer, as referenced by the ECS task definition."
  type        = string
  default     = "larswillrich/printtillthousand:first"
}

variable "log_retention_days" {
  description = "Days the producer's CloudWatch logs are kept. Must be a value CloudWatch accepts."
  type        = number
  default     = 7

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653], var.log_retention_days)
    error_message = "log_retention_days must be one of the values CloudWatch Logs supports, for example 7, 14 or 30."
  }
}
