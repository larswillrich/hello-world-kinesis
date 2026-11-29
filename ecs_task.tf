# EC2 hosts for the ECS cluster. The AMI is an ECS-optimized image from the
# time this project was written; see README "Known limitations".

resource "aws_launch_configuration" "lunch_config" {
  name                 = "lunch_config"
  image_id             = "ami-0a74b180a0c97ecd1"
  instance_type        = "t3.large"
  iam_instance_profile = aws_iam_instance_profile.ecs-instance-profile.id
  user_data            = filebase64("./userdata.sh")
  key_name             = aws_key_pair.keyPairForEc2.key_name

  security_groups = [aws_security_group.allow_ssh.id]
}

resource "aws_autoscaling_group" "autoscaling_group" {
  availability_zones    = [var.availability_zone]
  desired_capacity      = 1
  max_size              = 1
  min_size              = 1
  protect_from_scale_in = true

  launch_configuration = aws_launch_configuration.lunch_config.name

  # The instances need the log permission before the producer starts.
  depends_on = [aws_iam_role_policy.ecs-instance-logs]
}

resource "aws_ecs_capacity_provider" "capacity_provider" {
  name = "my_capacity_provider6"

  auto_scaling_group_provider {
    auto_scaling_group_arn         = aws_autoscaling_group.autoscaling_group.arn
    managed_termination_protection = "ENABLED"

    managed_scaling {
      maximum_scaling_step_size = 1
      minimum_scaling_step_size = 1
      status                    = "ENABLED"
      target_capacity           = 1
    }
  }
}

resource "aws_ecs_task_definition" "service" {
  family = "service"

  container_definitions = templatefile("${path.module}/service.json.tftpl", {
    image       = var.producer_image
    region      = var.aws_region
    stream_name = aws_kinesis_stream.test_stream.name
    log_group   = aws_cloudwatch_log_group.producer.name
  })

  task_role_arn = aws_iam_role.ecs-task-role.arn
}

resource "aws_ecs_cluster" "myCluster" {
  name = "myCluster"
}

# Since AWS provider v4 the capacity providers of a cluster are managed through
# this separate resource instead of arguments on aws_ecs_cluster.
resource "aws_ecs_cluster_capacity_providers" "myCluster" {
  cluster_name       = aws_ecs_cluster.myCluster.name
  capacity_providers = [aws_ecs_capacity_provider.capacity_provider.name]

  default_capacity_provider_strategy {
    capacity_provider = aws_ecs_capacity_provider.capacity_provider.name
    weight            = 1
    base              = 0
  }
}

resource "aws_ecs_service" "service" {
  name            = "service"
  cluster         = aws_ecs_cluster.myCluster.id
  task_definition = aws_ecs_task_definition.service.arn
  desired_count   = 1

  capacity_provider_strategy {
    capacity_provider = aws_ecs_capacity_provider.capacity_provider.name
    weight            = 1
  }

  # The capacity provider must be associated with the cluster before a service
  # can use it.
  depends_on = [aws_ecs_cluster_capacity_providers.myCluster]
}
