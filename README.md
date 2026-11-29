# hello-world-kinesis

A small reference project that runs a Python **Kinesis producer** in a Docker
container on **Amazon ECS** (EC2 launch type) and provisions everything it needs
with **Terraform**. It is meant as a hands-on starting point for AWS Kinesis and
ECS, not as production code.

## What it does

1. Terraform creates a Kinesis data stream (`terraform-kinesis-test`, 1 shard,
   48 h retention).
2. Terraform creates an ECS cluster backed by an Auto Scaling group of EC2
   instances (one instance, managed scaling and termination protection).
3. An ECS service runs the `producer` container, which sends a JSON record to the
   stream every 5 seconds (1000 records by default) and logs the result.

## Features

- Infrastructure as code for stream, cluster, capacity provider, service and IAM
- Least-privilege task role: the container may only call `kinesis:PutRecord` on
  the one stream
- Producer configurable via environment variables (region, stream name, interval,
  record count, log level)
- Producer keeps running after transient AWS errors and exits with a non-zero
  code if any record could not be sent
- Container runs as a non-root user on a supported Python base image

## Tech stack

| Area            | Technology                                   |
|-----------------|----------------------------------------------|
| Producer        | Python 3.12, boto3                           |
| Container       | Docker (`python:3.12-slim`)                  |
| Orchestration   | Amazon ECS on EC2, Auto Scaling group        |
| Streaming       | Amazon Kinesis Data Streams                  |
| Infrastructure  | Terraform (AWS provider 5.x)                 |

## Project structure

```
.
├── main.py                  # Kinesis producer (the application)
├── requirements.txt         # Python dependencies (boto3)
├── Dockerfile               # Container image for the producer
├── service.json             # ECS container definition used by the task definition
├── provider.tf              # Terraform and AWS provider configuration
├── variables.tf             # Input variables (region, allowed SSH CIDRs)
├── kinesis.tf               # Kinesis data stream
├── ecs_task.tf              # ECS cluster, capacity provider, task definition, service, ASG
├── ecs_task_role.tf         # IAM task role for the producer (kinesis:PutRecord)
├── ecs-instance-role.tf     # IAM role and instance profile for the ECS EC2 hosts
├── ec2_provisioned.tf       # Security group, SSH key pair and a test EC2 instance
└── userdata.sh              # Registers the EC2 host with the ECS cluster
```

## Prerequisites

- An AWS account and credentials with permission to create IAM, EC2, ECS,
  Auto Scaling and Kinesis resources
- [Terraform](https://developer.hashicorp.com/terraform/install) 1.5 or newer
- [Docker](https://docs.docker.com/get-docker/) (with buildx for multi-platform images)
- Python 3.12 if you want to run the producer locally
- The AWS CLI (optional, for checking results)

## Running the producer locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export AWS_REGION=eu-west-1
export KINESIS_STREAM_NAME=terraform-kinesis-test   # must already exist
export SEND_INTERVAL_SECONDS=1 RECORD_COUNT=3
python main.py
```

AWS credentials are picked up by boto3 in the usual way (environment variables,
`~/.aws/credentials`, or SSO profile via `AWS_PROFILE`).

## Build the container image

```bash
docker build -t <your-dockerhub-user>/printtillthousand:first .
docker push <your-dockerhub-user>/printtillthousand:first
```

The image name in `service.json` must match the image you pushed.

## Deploy with Terraform

```bash
terraform init
terraform plan  -var 'allowed_ssh_cidrs=["203.0.113.10/32"]'   # optional, your IP for SSH
terraform apply -var 'allowed_ssh_cidrs=["203.0.113.10/32"]'
```

Without `allowed_ssh_cidrs` no SSH access is opened. Terraform state is local by
default; add a remote backend (for example S3 with DynamoDB locking) before
sharing the project.

Check the result:

```bash
aws kinesis describe-stream-summary --stream-name terraform-kinesis-test
# the CloudWatch metric IncomingRecords shows the producer's writes
aws ecs list-tasks --cluster myCluster
```

Tear everything down with `terraform destroy` when you are done, since the ECS
instance and the test EC2 instance cost money while running.

## Configuration

### Producer (`main.py`) environment variables

| Variable               | Default               | Description                                   |
|------------------------|-----------------------|-----------------------------------------------|
| `AWS_REGION`           | `eu-west-1`           | Region of the Kinesis stream                  |
| `KINESIS_STREAM_NAME`  | `terraform-kinesis-test` | Name of the stream to write to             |
| `SEND_INTERVAL_SECONDS`| `5`                   | Pause between two records, in seconds         |
| `RECORD_COUNT`         | `1000`                | Number of records to send before exiting      |
| `LOG_LEVEL`            | `INFO`                | Python logging level                          |

Credentials are never read from the repository. On ECS they come from the task
role defined in `ecs_task_role.tf`.

### Terraform input variables (`variables.tf`)

| Variable            | Default       | Description                                                  |
|---------------------|---------------|--------------------------------------------------------------|
| `aws_region`        | `eu-west-1`   | Region for all resources                                     |
| `allowed_ssh_cidrs` | `[]`          | CIDR blocks allowed to reach SSH (port 22). Empty = no SSH   |

## Known limitations

- The EC2 instances use a hard-coded AMI ID and the EOL Ubuntu 14.04 image is
  used for the test instance. Replace them with a current ECS-optimized AMI.
- `aws_launch_configuration` is deprecated by AWS; launch templates are the
  successor.
- The SSH public key is stored in `ec2_provisioned.tf`.
- Ports 80 and 443 are open to `0.0.0.0/0` on the shared security group.
- The Terraform state is local and not encrypted.
- The stream has one shard, so throughput is limited to 1 MB/s or 1000 records/s.

## License

No license file is included. All rights are reserved by the author unless a
license is added.
