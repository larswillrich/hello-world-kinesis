variable "aws_region" {
  description = "AWS region for all resources."
  type        = string
  default     = "eu-west-1"
}

variable "allowed_ssh_cidrs" {
  description = "CIDR blocks allowed to open SSH (port 22) to the EC2 instances. Empty list = no SSH access."
  type        = list(string)
  default     = []
}
