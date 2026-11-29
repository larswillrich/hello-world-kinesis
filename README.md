# hello-world-kinesis

A small reference project that runs a Python **Kinesis producer** in a Docker
container on **Amazon ECS** (EC2 launch type) and provisions everything it needs
with **Terraform**. It is meant as a hands-on starting point for AWS Kinesis and
ECS, not as production code.

## What it does

1. Terraform creates a Kinesis data stream (`terraform-kinesis-test` by default,
   1 shard, 48 h retention).
2. Terraform creates an ECS cluster backed by an Auto Scaling group of EC2
   instances (one instance, managed scaling and termination protection).
3. An ECS service runs the `producer` container, which sends a JSON record to the
   stream every 5 seconds (1000 records by default). Its output goes to the
   CloudWatch log group `/ecs/producer`.

## Features

- Infrastructure as code for stream, cluster, capacity provider, service, logs and IAM
- Least-privilege task role: the container may only call `kinesis:PutRecord` on
  the one stream
- Producer configurable through command line options or environment variables
  (region, stream name, interval, record count, partition key, log level)
- `--dry-run` prints the records as JSON without contacting AWS
- Producer keeps running after transient AWS errors and exits with a non-zero
  code if any record could not be sent (`2` for invalid configuration)
- Terraform variables with validation (stream name, shard count, retention,
  SSH CIDRs, log retention) and outputs for the stream, cluster, service, role and log group
- Container logs in CloudWatch Logs with a configurable retention
- Unit tests that need no AWS account, plus a CI pipeline (tests, image build,
  Terraform format and validate)
- Container runs as a non-root user on a supported Python base image
- Dependabot keeps Python, Docker, Terraform and GitHub Actions dependencies current

## Tech stack

| Area            | Technology                                   |
|-----------------|----------------------------------------------|
| Producer        | Python 3.12, boto3                           |
| Tests           | Python `unittest` (standard library only)    |
| Container       | Docker (`python:3.12-slim`)                  |
| Orchestration   | Amazon ECS on EC2, Auto Scaling group        |
| Streaming       | Amazon Kinesis Data Streams                  |
| Logging         | Amazon CloudWatch Logs (awslogs driver)      |
| Infrastructure  | Terraform (AWS provider 5.x)                 |
| CI              | GitHub Actions                               |

## Project structure

```
.
├── main.py                  # Kinesis producer (the application)
├── tests/test_main.py       # Unit tests for the producer
├── requirements.txt         # Python dependencies (boto3)
├── Dockerfile               # Container image for the producer
├── .dockerignore            # Files kept out of the image build context
├── service.json.tftpl       # ECS container definition (rendered by Terraform)
├── provider.tf              # Terraform and AWS provider configuration
├── variables.tf             # Input variables
├── outputs.tf               # Output values (stream, cluster, service, role, log group)
├── kinesis.tf               # Kinesis data stream
├── ecs_task.tf              # ECS cluster, capacity provider, task definition, service, ASG
├── ecs_task_role.tf         # IAM task role for the producer (kinesis:PutRecord)
├── cloudwatch_logs.tf       # Log group for the producer and its write permission
├── ecs-instance-role.tf     # IAM role and instance profile for the ECS EC2 hosts
├── ec2_provisioned.tf       # Security group, SSH key pair and a test EC2 instance
├── userdata.sh              # Registers the EC2 host with the ECS cluster
└── .github/
    ├── workflows/ci.yml     # CI: unit tests, image build, Terraform fmt and validate
    └── dependabot.yml       # Weekly dependency update checks
```

## Prerequisites

- An AWS account and credentials with permission to create IAM, EC2, ECS,
  Auto Scaling, CloudWatch Logs and Kinesis resources
- [Terraform](https://developer.hashicorp.com/terraform/install) 1.5 or newer
- [Docker](https://docs.docker.com/get-docker/) (with buildx for multi-platform images)
- Python 3.12 if you want to run the producer or the tests locally
- The AWS CLI (optional, for checking results)

## Running the producer locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Print the records without sending anything (no AWS access needed)
python main.py --dry-run --count 3

# Send three records to a stream that already exists
export AWS_REGION=eu-west-1
export KINESIS_STREAM_NAME=terraform-kinesis-test
python main.py --interval 1 --count 3
```

AWS credentials are picked up by boto3 in the usual way (environment variables,
`~/.aws/credentials`, or SSO profile via `AWS_PROFILE`).

Show all options with `python main.py --help`.

## Tests

```bash
python -m unittest -v
```

The tests cover settings parsing and validation, the payload format, the send
loop (including continuing after a failed record) and the exit codes. They use a
fake Kinesis client, so no AWS account, credentials or boto3 are needed. CI runs
the same command on every push and pull request.

## Build the container image

```bash
docker build -t <your-dockerhub-user>/printtillthousand:first .
docker push <your-dockerhub-user>/printtillthousand:first
```

The image name must match `producer_image` in Terraform (default
`larswillrich/printtillthousand:first`). CI builds the image on every push but
never pushes it.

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
terraform output                                  # stream, cluster, service, log group
aws kinesis describe-stream-summary --stream-name terraform-kinesis-test
# the CloudWatch metric IncomingRecords shows the producer's writes
aws logs tail /ecs/producer --follow              # the producer's log lines
aws ecs list-tasks --cluster myCluster
```

Tear everything down with `terraform destroy` when you are done, since the ECS
instance and the test EC2 instance cost money while running.

## Configuration

### Producer options

Each setting can be given as a command line option or an environment variable.
Command line options win over environment variables, and environment variables
win over the defaults. Blank environment variables count as not set.

| Option            | Environment variable    | Default                  | Description                                  |
|-------------------|-------------------------|--------------------------|----------------------------------------------|
| `--region`        | `AWS_REGION`            | `eu-west-1`              | Region of the Kinesis stream                 |
| `--stream`        | `KINESIS_STREAM_NAME`   | `terraform-kinesis-test` | Name of the stream to write to               |
| `--interval`      | `SEND_INTERVAL_SECONDS` | `5`                      | Pause before each record, in seconds         |
| `--count`         | `RECORD_COUNT`          | `1000`                   | Number of records to send before exiting     |
| `--partition-key` | -                       | `thing_id`               | Partition key used for every record          |
| `--log-level`     | `LOG_LEVEL`             | `INFO`                   | `DEBUG`, `INFO`, `WARNING` or `ERROR`        |
| `--dry-run`       | -                       | off                      | Print the records as JSON instead of sending  |

Exit codes: `0` all records sent, `1` at least one record failed, `2` invalid
configuration.

Each record is a JSON document such as:

```json
{"message": "hello world", "name": "Lars", "sequence": 1, "sent_at": "2026-01-02T03:04:05+00:00"}
```

Credentials are never read from the repository. On ECS they come from the task
role defined in `ecs_task_role.tf`.

### Terraform input variables

| Variable                  | Default                       | Description                                                       |
|---------------------------|-------------------------------|-------------------------------------------------------------------|
| `aws_region`              | `eu-west-1`                   | Region for all resources                                          |
| `availability_zone`       | `eu-west-1c`                  | Availability zone of the ECS Auto Scaling group (must match the region) |
| `allowed_ssh_cidrs`       | `[]`                          | IPv4 CIDR blocks allowed to reach SSH (port 22). Empty = no SSH   |
| `stream_name`             | `terraform-kinesis-test`      | Name of the Kinesis stream (1 to 128 letters, digits, `_`, `.`, `-`) |
| `stream_shard_count`      | `1`                           | Number of shards (1 MB/s or 1000 records/s each for writes)       |
| `stream_retention_hours`  | `48`                          | Retention of records in the stream, 24 to 8760 hours              |
| `producer_image`          | `larswillrich/printtillthousand:first` | Container image of the producer                           |
| `log_retention_days`      | `7`                           | Retention of the producer's CloudWatch logs (CloudWatch values only) |

The stream name is passed to the container as `KINESIS_STREAM_NAME` and the
region as `AWS_REGION`, so changing `stream_name` or `aws_region` updates the
producer as well.

### Terraform outputs

| Output               | Description                                        |
|----------------------|----------------------------------------------------|
| `stream_name`        | Name of the Kinesis data stream                    |
| `stream_arn`         | ARN of the Kinesis data stream                     |
| `ecs_cluster_name`   | Name of the ECS cluster                            |
| `ecs_service_name`   | Name of the ECS service that runs the producer     |
| `task_role_arn`      | ARN of the IAM role the producer container uses    |
| `producer_log_group` | CloudWatch log group with the producer's output    |

## Known limitations

- The EC2 instances use a hard-coded AMI ID and the EOL Ubuntu 14.04 image is
  used for the test instance. Replace them with a current ECS-optimized AMI.
- `aws_launch_configuration` is deprecated by AWS; launch templates are the
  successor.
- The SSH public key is stored in `ec2_provisioned.tf`.
- The Terraform state is local and not encrypted.
- Changing `stream_name` replaces the Kinesis stream (and its data), and
  changing `aws_region` or `availability_zone` affects most resources. Plan
  before applying such changes to an existing deployment.
- The Terraform checks in CI (`fmt`, `validate`) do not run a `plan` or check
  the AWS resources themselves.
- The producer sends records in a fixed loop; there is no backpressure handling
  beyond logging the failed record.

## License

No license file is included. All rights are reserved by the author unless a
license is added.
